import os, sys, json, base64, urllib.request, pathlib
key = [l.split("=",1)[1].strip().strip("\"'") for l in open(os.path.expanduser("~/.config/mise/secrets.env"),encoding="utf8") if l.startswith("GEMINI_API_KEY=")][0]
model = sys.argv[1]; out = sys.argv[2]; prompt = sys.argv[3]
body = {"contents":[{"parts":[{"text":prompt}]}], "generationConfig":{"responseModalities":["IMAGE"], "imageConfig":{"aspectRatio":"4:3"}}}
req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}", data=json.dumps(body).encode(), headers={"Content-Type":"application/json"})
try:
    r = json.load(urllib.request.urlopen(req, timeout=180))
except urllib.error.HTTPError as e:
    print("HTTP", e.code, e.read().decode()[:300]); sys.exit(1)
for c in r.get("candidates",[]):
    for p in c.get("content",{}).get("parts",[]):
        d = p.get("inlineData") or p.get("inline_data")
        if d:
            pathlib.Path(out).write_bytes(base64.b64decode(d["data"])); print("saved", out, len(base64.b64decode(d["data"]))); sys.exit(0)
print("no image in reply:", json.dumps(r)[:300]); sys.exit(2)
