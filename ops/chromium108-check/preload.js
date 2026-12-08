// Stands in for Eagle's `eagle` global and for the `serve` routes the plugin calls, so the built plugin can run outside Eagle.
// Arguments (from the main script): --mock-mode=file|plugin  --mock-theme=DARK|LIGHT  --mock-locale=en|zh_CN|zh_TW|ja_JP  --mock-demo=1
// With --mock-demo the search returns generated gradient thumbnails (no real library content), for README screenshots.
const arg = (n) => (process.argv.find((a) => a.startsWith(`--${n}=`)) || "").split("=")[1];
const mode = arg("mock-mode") || "file";
const theme = arg("mock-theme") || "DARK";
const locale = arg("mock-locale") || "zh_CN";
const demo = arg("mock-demo") === "1";

const cfg = {
  embed: { provider: "gemini", model: "gemini-embedding-2", dim: 1536, base_url: "https://generativelanguage.googleapis.com/v1beta", api_key_env: "GEMINI_API_KEY" },
  key_present: true,
  sources: { provider: "default", model: "default", dim: "default", base_url: "default", api_key_env: "default" },
  locked: [],
  catalog: {
    gemini: { defaults: { model: "gemini-embedding-2", dim: 1536, api_key_env: "GEMINI_API_KEY", base_url: "x" }, models: { "gemini-embedding-2": [128, 3072] } },
    jina: { defaults: { model: "jina-embeddings-v4", dim: 1024, api_key_env: "JINA_API_KEY", base_url: "y" }, models: { "jina-embeddings-v4": [1, 2048] } },
  },
  config_path: "C:\\Users\\you\\.config\\eagle-embed\\config.toml", secrets_path: "C:\\Users\\you\\.config\\mise\\secrets.env",
  running: { model: "gemini-embedding-2", dim: 1536 }, vectors: 924,
};

// Soft generated artwork: three colours, two blobs. Not taken from any library.
const PALETTES = [
  ["#f6d365", "#fda085", "#fff1eb"], ["#a1c4fd", "#c2e9fb", "#ffffff"], ["#d4fc79", "#96e6a1", "#f0fff4"], ["#fbc2eb", "#a6c1ee", "#fff0fa"],
  ["#ffecd2", "#fcb69f", "#fff8f0"], ["#84fab0", "#8fd3f4", "#effffb"], ["#e0c3fc", "#8ec5fc", "#f7f0ff"], ["#f5576c", "#f093fb", "#fff0f3"],
  ["#4facfe", "#00f2fe", "#eefcff"], ["#43e97b", "#38f9d7", "#f0fff9"], ["#fa709a", "#fee140", "#fff7ea"], ["#30cfd0", "#330867", "#e6e6ff"],
];
const NAMES = ["Pastel dusk poster", "Soft gradient cover", "Mint paper study", "Cotton candy sky", "Peach grain print", "Aqua wash", "Lilac haze", "Rose bloom", "Ice glow", "Fresh green field", "Sunset ribbon", "Deep teal night"];
const svg = (i) => {
  const [a, b, c] = PALETTES[i % PALETTES.length];
  const s = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 240"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs><rect width="240" height="240" fill="url(#g)"/><circle cx="${70 + (i * 37) % 110}" cy="${80 + (i * 53) % 90}" r="${46 + (i * 11) % 30}" fill="${c}" fill-opacity=".55"/><rect x="${20 + (i * 29) % 90}" y="${130 + (i * 17) % 50}" width="120" height="36" rx="18" fill="#fff" fill-opacity=".35"/></svg>`;
  return "data:image/svg+xml;utf8," + encodeURIComponent(s);
};
const demoItems = NAMES.map((name, i) => ({ id: "demo" + i, name, thumbnailURL: svg(i) }));
// A shot script may set window.__REAL_ITEMS__ (id, name, score, thumbnailURL) to show real results instead of the generated ones.
const cur = () => window.__REAL_ITEMS__ || demoItems;

const json = (o) => new Response(JSON.stringify(o), { status: 200, headers: { "Content-Type": "application/json" } });
// The index button: POST /index starts a run and GET /index/status reports whatever a shot script put in window.__INDEX__.
const idleIndex = { state: "idle", total: 924, todo: 0, embedded: 0, failed: 0, removed: 0, reason: null, error: null, finished_at: null };
const indexNow = () => window.__INDEX__ || idleIndex;
const of = window.fetch.bind(window);
window.fetch = (u, o) => {
  const url = String(u);
  if (url.includes("/config")) return Promise.resolve(json(cfg));
  if (demo && url.includes("/index/status")) return Promise.resolve(json(indexNow()));
  if (demo && /\/index$/.test(url) && o && o.method === "POST") return Promise.resolve(new Response(JSON.stringify(indexNow()), { status: 202, headers: { "Content-Type": "application/json" } }));
  if (demo && url.includes("/health")) return Promise.resolve(json({ model: "gemini-embedding-2", dim: 1536, vectors: 924, eagle: true }));
  if (demo && /\/(search|like)\?/.test(url)) return Promise.resolve(json({ results: cur().map((it, i) => ({ id: it.id, score: it.score ?? 0.82 - i * 0.025 })) }));
  return of(u, o);
};
localStorage.setItem("eagleEmbed.serveToken", "abc");
localStorage.setItem("eagleEmbed.modelMode", mode);
window.eagle = {
  onPluginCreate: (cb) => setTimeout(cb, 0), onPluginShow() {}, onThemeChanged() {},
  app: { theme, locale },
  window: { setSize: async () => {} },
  item: { select: async () => {}, getByIds: async (ids) => cur().filter((it) => ids.includes(it.id)) },
  log: { info() {}, warn() {}, error() {}, debug() {} },
};
