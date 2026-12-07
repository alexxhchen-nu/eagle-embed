// Package main is the Flow Launcher adapter. Flow starts this program for every call and passes the
// JSON-RPC request as the first argument; the reply goes to stdout. Only stdout carries data: output on
// stderr can make Flow discard the reply. It holds no search logic: it asks `serve` (docs/DESIGN.md section 4).
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strconv"
	"strings"
	"time"
)

const (
	defaultBase = "http://127.0.0.1:8737"
	resultCount = 12
	minQueryLen = 2
	debounce    = 300 * time.Millisecond
)

type action struct {
	Method              string `json:"method"`
	Parameters          []any  `json:"parameters"`
	DontHideAfterAction bool   `json:"dontHideAfterAction"`
}

type result struct {
	Title         string  `json:"Title"`
	SubTitle      string  `json:"SubTitle"`
	IcoPath       string  `json:"IcoPath"`
	Score         int     `json:"Score"`
	ContextData   []any   `json:"ContextData,omitempty"`
	JsonRPCAction *action `json:"JsonRPCAction,omitempty"`
}

type response struct {
	Result []result `json:"result"`
}

type request struct {
	Method     string            `json:"method"`
	Parameters []json.RawMessage `json:"parameters"`
}

type hit struct {
	ID    string  `json:"id"`
	Name  string  `json:"name"`
	Score float64 `json:"score"`
}

type serveReply struct {
	Results []hit    `json:"results"`
	Error   string   `json:"error"`
	Matches []string `json:"matches"`
}

const icon = "Images/icon.png"

// baseURL accepts only loopback http(s) addresses: queries must never leave this computer.
func baseURL(raw string) (string, error) {
	if strings.TrimSpace(raw) == "" {
		return defaultBase, nil
	}
	u, err := url.Parse(strings.TrimSpace(raw))
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") {
		return "", fmt.Errorf("EAGLE_EMBED_URL must be an http(s) address on this computer")
	}
	switch u.Hostname() {
	case "127.0.0.1", "localhost", "::1":
		return u.Scheme + "://" + u.Host, nil
	}
	return "", fmt.Errorf("EAGLE_EMBED_URL must point at this computer (127.0.0.1 or localhost), got %q", u.Hostname())
}

func info(title, sub string) []result {
	return []result{{Title: title, SubTitle: sub, IcoPath: icon}}
}

// parseQuery turns the text after the keyword into (mode, argument): "like <name>" or a plain description.
func parseQuery(q string) (mode, arg string) {
	q = strings.TrimSpace(q)
	if strings.EqualFold(q, "like") { // "like" typed so far, name still to come
		return "like", ""
	}
	if rest, ok := strings.CutPrefix(strings.ToLower(q), "like "); ok {
		return "like", strings.TrimSpace(q[len(q)-len(rest):])
	}
	return "search", q
}

func fetch(client *http.Client, base, path string, params url.Values) (int, serveReply, error) {
	resp, err := client.Get(base + path + "?" + params.Encode())
	if err != nil {
		return 0, serveReply{}, err
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(io.LimitReader(resp.Body, 4<<20))
	var r serveReply
	if err := json.Unmarshal(body, &r); err != nil {
		return -1, serveReply{Error: fmt.Sprintf("the service sent a reply that is not JSON (HTTP %d)", resp.StatusCode)}, nil
	}
	return resp.StatusCode, r, nil
}

func hitsToResults(hits []hit) []result {
	out := make([]result, 0, len(hits))
	for i, h := range hits {
		pct := int(h.Score*100 + 0.5)
		if pct < 0 {
			pct = 0
		}
		if pct > 100 {
			pct = 100
		}
		out = append(out, result{
			Title:       h.Name,
			SubTitle:    fmt.Sprintf("%d%% similar - Enter opens it in Eagle, Shift+Enter for more", pct),
			IcoPath:     icon,
			Score:       1000 - i, // keep the service's order: Flow sorts by Score
			ContextData: []any{h.ID, h.Name},
			JsonRPCAction: &action{
				Method:     "Flow.Launcher.OpenUrl",
				Parameters: []any{"eagle://item/" + h.ID, false},
			},
		})
	}
	return out
}

// handleQuery maps one query to Flow results. It never returns an error: failures become result rows.
func handleQuery(client *http.Client, base, q string) []result {
	mode, arg := parseQuery(q)
	if len([]rune(arg)) < minQueryLen {
		return info("Describe the image you want", "Any language. Or: es like <part of an item name>")
	}
	var status int
	var r serveReply
	var err error
	if mode == "like" {
		status, r, err = fetch(client, base, "/like", url.Values{"id": {arg}, "k": {strconv.Itoa(resultCount)}})
	} else {
		status, r, err = fetch(client, base, "/search", url.Values{"q": {arg}, "k": {strconv.Itoa(resultCount)}})
	}
	if err != nil {
		var re result
		re = result{
			Title:    "The search service is not running",
			SubTitle: "Press Enter to start it (or run: uv run --script eagle_embed.py serve)",
			IcoPath:  icon,
			JsonRPCAction: &action{
				Method:     "Flow.Launcher.ShellRun",
				Parameters: []any{"schtasks /run /tn eagle-embed-serve", "cmd.exe"},
			},
		}
		return []result{re}
	}
	switch {
	case status == 409:
		out := info(r.Error, "Type more of the name")
		for _, m := range r.Matches {
			if len(out) > resultCount {
				break
			}
			out = append(out, result{Title: m, SubTitle: "matches your text", IcoPath: icon})
		}
		return out
	case status == 503:
		return info("Nothing is indexed yet", r.Error)
	case status == 502:
		return info("The embedding service failed", r.Error)
	case status != 200:
		msg := r.Error
		if msg == "" {
			msg = "HTTP " + strconv.Itoa(status)
		}
		return info("Search failed", msg)
	}
	if len(r.Results) == 0 {
		return info("Nothing found", arg)
	}
	return hitsToResults(r.Results)
}

// contextMenu offers copy-name and find-similar for the item whose ContextData is [id, name].
func contextMenu(data []json.RawMessage) []result {
	if len(data) == 0 {
		return nil
	}
	var inner []string
	if err := json.Unmarshal(data[0], &inner); err != nil || len(inner) < 2 {
		return nil
	}
	return []result{
		{
			Title: "Copy name", SubTitle: inner[1], IcoPath: icon,
			JsonRPCAction: &action{Method: "Flow.Launcher.CopyToClipboard", Parameters: []any{inner[1], false, true}},
		},
		{
			Title: "Copy Eagle link", SubTitle: "eagle://item/" + inner[0], IcoPath: icon,
			JsonRPCAction: &action{Method: "Flow.Launcher.CopyToClipboard", Parameters: []any{"eagle://item/" + inner[0], false, true}},
		},
	}
}

// superseded implements the keystroke debounce across processes: Flow starts one process per keystroke.
// Each writes a ticket, waits, and only the process that still holds the newest ticket goes on.
func superseded(path string, wait time.Duration) bool {
	ticket := strconv.FormatInt(time.Now().UnixNano(), 10) + "-" + strconv.Itoa(os.Getpid())
	if err := os.WriteFile(path, []byte(ticket), 0o600); err != nil {
		return false // cannot debounce: just search
	}
	time.Sleep(wait)
	cur, err := os.ReadFile(path)
	return err == nil && string(cur) != ticket
}

func run(args []string, stdout io.Writer, env func(string) string, client *http.Client, wait time.Duration) int {
	out := response{Result: []result{}}
	if len(args) >= 1 {
		var req request
		if err := json.Unmarshal([]byte(args[0]), &req); err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
		switch req.Method {
		case "query":
			var q string
			if len(req.Parameters) > 0 {
				_ = json.Unmarshal(req.Parameters[0], &q)
			}
			base, err := baseURL(env("EAGLE_EMBED_URL"))
			if err != nil {
				out.Result = info("Bad setting", err.Error())
			} else if superseded(os.TempDir()+string(os.PathSeparator)+"eagle-embed-flow.ticket", wait) {
				out.Result = []result{} // a newer keystroke is being handled
			} else {
				out.Result = handleQuery(client, base, q)
			}
		case "context_menu":
			out.Result = contextMenu(req.Parameters)
		}
	}
	b, _ := json.Marshal(out)
	fmt.Fprintln(stdout, string(b))
	return 0
}

func main() {
	client := &http.Client{Timeout: 15 * time.Second}
	os.Exit(run(os.Args[1:], os.Stdout, os.Getenv, client, debounce))
}
