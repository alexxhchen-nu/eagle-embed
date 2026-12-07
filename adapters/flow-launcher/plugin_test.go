package main

import (
	"bytes"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

func stub(t *testing.T, status int, body string, seen *string) *httptest.Server {
	t.Helper()
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if seen != nil {
			*seen = r.URL.Path + "?" + r.URL.RawQuery
		}
		w.WriteHeader(status)
		_, _ = w.Write([]byte(body))
	}))
	t.Cleanup(srv.Close)
	return srv
}

func TestBaseURLOnlyAcceptsThisComputer(t *testing.T) {
	good := map[string]string{
		"":                        defaultBase,
		"http://127.0.0.1:9000/x": "http://127.0.0.1:9000",
		"http://localhost:8737":   "http://localhost:8737",
	}
	for in, want := range good {
		if got, err := baseURL(in); err != nil || got != want {
			t.Errorf("baseURL(%q) = %q, %v; want %q", in, got, err, want)
		}
	}
	for _, bad := range []string{"http://example.com", "http://192.168.1.2:8737", "http://0.0.0.0:8737", "ftp://127.0.0.1", "nonsense", "file:///c:/x"} {
		if _, err := baseURL(bad); err == nil {
			t.Errorf("baseURL(%q) accepted", bad)
		}
	}
}

func TestParseQuery(t *testing.T) {
	cases := []struct{ in, mode, arg string }{
		{"retro poster", "search", "retro poster"},
		{"  复古海报 ", "search", "复古海报"},
		{"like taigu-manga", "like", "taigu-manga"},
		{"LIKE Taigu Manga", "like", "Taigu Manga"},
		{"likeable poster", "search", "likeable poster"},
	}
	for _, c := range cases {
		if m, a := parseQuery(c.in); m != c.mode || a != c.arg {
			t.Errorf("parseQuery(%q) = %q,%q; want %q,%q", c.in, m, a, c.mode, c.arg)
		}
	}
}

func TestSearchMapsHitsInOrderWithOpenAction(t *testing.T) {
	var seen string
	srv := stub(t, 200, `{"results":[{"id":"A1","name":"first","score":0.634},{"id":"B2","name":"second","score":0.5}]}`, &seen)
	res := handleQuery(srv.Client(), srv.URL, "复古 海报&x")
	if !strings.HasPrefix(seen, "/search?") || !strings.Contains(seen, "q=%E5%A4%8D%E5%8F%A4+%E6%B5%B7%E6%8A%A5%26x") || !strings.Contains(seen, "k=12") {
		t.Fatalf("request = %q", seen)
	}
	if len(res) != 2 || res[0].Title != "first" || res[1].Title != "second" {
		t.Fatalf("results = %+v", res)
	}
	if res[0].Score <= res[1].Score {
		t.Errorf("Flow sorts by Score; order lost: %d <= %d", res[0].Score, res[1].Score)
	}
	if !strings.HasPrefix(res[0].SubTitle, "63% similar") {
		t.Errorf("subtitle = %q", res[0].SubTitle)
	}
	a := res[0].JsonRPCAction
	if a == nil || a.Method != "Flow.Launcher.OpenUrl" || a.Parameters[0] != "eagle://item/A1" || a.Parameters[1] != false {
		t.Errorf("action = %+v", a)
	}
}

func TestLikeUsesTheLikeEndpoint(t *testing.T) {
	var seen string
	srv := stub(t, 200, `{"results":[{"id":"C3","name":"near","score":0.8}]}`, &seen)
	res := handleQuery(srv.Client(), srv.URL, "like taigu")
	if !strings.HasPrefix(seen, "/like?") || !strings.Contains(seen, "id=taigu") || len(res) != 1 {
		t.Fatalf("seen=%q res=%+v", seen, res)
	}
}

func TestShortQueryDoesNotCallTheService(t *testing.T) {
	var calls int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { atomic.AddInt32(&calls, 1) }))
	defer srv.Close()
	for _, q := range []string{"", " ", "a", "like ", "like x"} {
		res := handleQuery(srv.Client(), srv.URL, q)
		if len(res) != 1 || res[0].JsonRPCAction != nil {
			t.Errorf("%q -> %+v", q, res)
		}
	}
	if calls != 0 {
		t.Errorf("service was called %d times", calls)
	}
}

func TestEveryServiceErrorBecomesARowNotACrash(t *testing.T) {
	cases := []struct {
		status int
		body   string
		title  string
	}{
		{409, `{"error":"27 items match 'poster'","matches":["p-one","p-two"]}`, "27 items match 'poster'"},
		{503, `{"error":"no vectors for x"}`, "Nothing is indexed yet"},
		{502, `{"error":"upstream down"}`, "The embedding service failed"},
		{400, `{"error":"bad k"}`, "Search failed"},
		{500, `{}`, "Search failed"},
	}
	for _, c := range cases {
		srv := stub(t, c.status, c.body, nil)
		res := handleQuery(srv.Client(), srv.URL, "retro poster")
		if len(res) == 0 || res[0].Title != c.title {
			t.Errorf("%d -> %+v", c.status, res)
		}
	}
	srv := stub(t, 409, `{"error":"2 items","matches":["p-one","p-two"]}`, nil)
	if res := handleQuery(srv.Client(), srv.URL, "like poster"); len(res) != 3 || res[1].Title != "p-one" {
		t.Errorf("409 list = %+v", res)
	}
	bad := stub(t, 200, `<html>`, nil)
	if res := handleQuery(bad.Client(), bad.URL, "retro poster"); res[0].Title != "Search failed" || !strings.Contains(res[0].SubTitle, "not JSON") {
		t.Errorf("html reply -> %+v", res)
	}
}

func TestServiceDownOffersToStartIt(t *testing.T) {
	srv := httptest.NewServer(nil)
	url := srv.URL
	srv.Close() // nothing listens any more
	res := handleQuery(&http.Client{Timeout: time.Second}, url, "retro poster")
	if len(res) != 1 || res[0].Title != "The search service is not running" {
		t.Fatalf("%+v", res)
	}
	a := res[0].JsonRPCAction
	if a == nil || a.Method != "Flow.Launcher.ShellRun" || !strings.Contains(a.Parameters[0].(string), "eagle-embed-serve") {
		t.Errorf("action = %+v", a)
	}
}

func TestContextMenuCopiesNameAndLink(t *testing.T) {
	res := contextMenu([]json.RawMessage{json.RawMessage(`["A1","first"]`)})
	if len(res) != 2 || res[0].JsonRPCAction.Parameters[0] != "first" || res[1].JsonRPCAction.Parameters[0] != "eagle://item/A1" {
		t.Fatalf("%+v", res)
	}
	if contextMenu(nil) != nil || contextMenu([]json.RawMessage{json.RawMessage(`"x"`)}) != nil {
		t.Error("bad context data must give no menu")
	}
}

func TestOnlyTheNewestKeystrokeSearches(t *testing.T) {
	path := filepath.Join(t.TempDir(), "ticket")
	var older atomic.Bool
	done := make(chan struct{})
	go func() { older.Store(superseded(path, 150*time.Millisecond)); close(done) }()
	time.Sleep(40 * time.Millisecond) // a newer keystroke arrives while the first waits
	newer := superseded(path, 150*time.Millisecond)
	<-done
	if !older.Load() || newer {
		t.Fatalf("older superseded=%v newer superseded=%v; want true,false", older.Load(), newer)
	}
	if superseded(path, 10*time.Millisecond) {
		t.Error("a lone keystroke must search")
	}
}

func TestRunSpeaksTheFlowProtocol(t *testing.T) {
	srv := stub(t, 200, `{"results":[{"id":"A1","name":"first","score":0.7}]}`, nil)
	env := func(k string) string {
		if k == "EAGLE_EMBED_URL" {
			return srv.URL
		}
		return ""
	}
	var out bytes.Buffer
	if code := run([]string{`{"method":"query","parameters":["retro poster"]}`}, &out, env, srv.Client(), 5*time.Millisecond); code != 0 {
		t.Fatalf("exit %d", code)
	}
	var got response
	if err := json.Unmarshal(out.Bytes(), &got); err != nil || len(got.Result) != 1 || got.Result[0].Title != "first" {
		t.Fatalf("out=%q err=%v", out.String(), err)
	}
	out.Reset()
	run([]string{`{"method":"unknown","parameters":[]}`}, &out, env, srv.Client(), 0)
	if strings.TrimSpace(out.String()) != `{"result":[]}` {
		t.Errorf("unknown method -> %q", out.String())
	}
	out.Reset()
	run(nil, &out, env, srv.Client(), 0)
	if strings.TrimSpace(out.String()) != `{"result":[]}` {
		t.Errorf("no args -> %q", out.String())
	}
	out.Reset()
	badEnv := func(string) string { return "http://example.com" }
	run([]string{`{"method":"query","parameters":["retro poster"]}`}, &out, badEnv, srv.Client(), 0)
	if !strings.Contains(out.String(), "Bad setting") {
		t.Errorf("off-machine url -> %q", out.String())
	}
	if _, err := os.Stat(os.TempDir()); err != nil {
		t.Fatal(err)
	}
}

// Results must not depend on the language of the machine that runs the tests.
func TestMain(m *testing.M) {
	osLangID = func() uint16 { return 0x0409 }
	os.Exit(m.Run())
}

func TestEveryLanguageHasEveryMessageWithTheSamePlaceholders(t *testing.T) {
	for code, table := range messages {
		if len(table) != len(messages["en"]) {
			t.Errorf("%s has %d messages, en has %d", code, len(table), len(messages["en"]))
		}
		for key, en := range messages["en"] {
			got, ok := table[key]
			if !ok || strings.TrimSpace(got) == "" {
				t.Errorf("%s is missing %q", code, key)
				continue
			}
			if strings.Count(got, "%d") != strings.Count(en, "%d") {
				t.Errorf("%s %q has %d placeholders, en has %d", code, key, strings.Count(got, "%d"), strings.Count(en, "%d"))
			}
		}
	}
}

func TestLanguageFollowsWindowsAndTheOverride(t *testing.T) {
	cases := []struct {
		override string
		id       uint16
		want     string
	}{
		{"", 0x0409, "en"}, {"", 0x0809, "en"}, // English (US, UK)
		{"", 0x0804, "zh_CN"}, {"", 0x1004, "zh_CN"}, // Simplified: China, Singapore
		{"", 0x0404, "zh_TW"}, {"", 0x0c04, "zh_TW"}, {"", 0x1404, "zh_TW"}, // Traditional: Taiwan, Hong Kong, Macao
		{"", 0x0411, "ja_JP"},
		{"", 0x040c, "en"},           // French: unsupported, falls back to English
		{"ja_JP", 0x0409, "ja_JP"},   // the override wins over Windows
		{"klingon", 0x0804, "zh_CN"}, // an unknown override is ignored
	}
	for _, c := range cases {
		if got := pickLang(c.override, c.id); got != c.want {
			t.Errorf("pickLang(%q, %#x) = %q, want %q", c.override, c.id, got, c.want)
		}
	}
}

func TestResultsAreInTheChosenLanguage(t *testing.T) {
	defer func() { lang = "en" }()
	srv := httptest.NewServer(nil)
	url := srv.URL
	srv.Close()
	env := func(k string) string {
		if k == "EAGLE_EMBED_LANG" {
			return "zh_CN"
		}
		return ""
	}
	var out bytes.Buffer
	if code := run([]string{`{"method":"query","parameters":["retro poster"]}`}, &out, func(k string) string {
		if k == "EAGLE_EMBED_URL" {
			return url
		}
		return env(k)
	}, &http.Client{Timeout: time.Second}, 0); code != 0 {
		t.Fatalf("exit %d", code)
	}
	if !strings.Contains(out.String(), "搜索服务没有运行") {
		t.Errorf("not Chinese: %s", out.String())
	}
}

func TestServiceDownActionFallsBackToTheSetupGuide(t *testing.T) {
	// Enter must never flash a console error for people who never registered the task.
	for _, want := range []string{"schtasks /query /tn eagle-embed-serve", "schtasks /run /tn eagle-embed-serve", "start", "github.com/alexxhchen-nu/eagle-embed"} {
		if !strings.Contains(startServiceCmd, want) {
			t.Errorf("startServiceCmd lacks %q: %s", want, startServiceCmd)
		}
	}
}
