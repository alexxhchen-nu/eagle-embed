const arg = (n) => (process.argv.find((a) => a.startsWith(`--${n}=`)) || "").split("=")[1];
const mode = arg("mock-mode") || "file";
const theme = arg("mock-theme") || "DARK";
const cfg = {
  embed: { provider: "gemini", model: "gemini-embedding-2", dim: 1536, base_url: "https://generativelanguage.googleapis.com/v1beta", api_key_env: "GEMINI_API_KEY" },
  key_present: true,
  sources: { provider: "default", model: "default", dim: "default", base_url: "default", api_key_env: "default" },
  locked: [],
  catalog: {
    gemini: { defaults: { model: "gemini-embedding-2", dim: 1536, api_key_env: "GEMINI_API_KEY", base_url: "x" }, models: { "gemini-embedding-2": [128, 3072] } },
    jina: { defaults: { model: "jina-embeddings-v4", dim: 1024, api_key_env: "JINA_API_KEY", base_url: "y" }, models: { "jina-embeddings-v4": [1, 2048] } },
  },
  config_path: "C:\\Users\\xiaohanchen\\.config\\eagle-embed\\config.toml", secrets_path: "C:\\s.env",
  running: { model: "gemini-embedding-2", dim: 1536 }, vectors: 924,
};
const of = window.fetch.bind(window);
window.fetch = (u, o) => String(u).includes("/config")
  ? Promise.resolve(new Response(JSON.stringify(cfg), { status: 200, headers: { "Content-Type": "application/json" } }))
  : of(u, o);
localStorage.setItem("eagleEmbed.serveToken", "abc");
localStorage.setItem("eagleEmbed.modelMode", mode);
window.eagle = {
  onPluginCreate: (cb) => setTimeout(cb, 0), onPluginShow() {}, onThemeChanged() {},
  app: { theme, locale: "zh_CN" },
  window: { setSize: async () => {} },
  item: { select: async () => {}, getByIds: async () => [] },
  log: { info() {}, warn() {}, error() {}, debug() {} },
};
