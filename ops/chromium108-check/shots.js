// README screenshots, taken in Electron 22.3.7 (Eagle 4.0's own Chromium 108) from the built plugin with generated demo results.
//   pwsh -NoProfile -File ops\chromium108-check\shots.ps1
const { app, BrowserWindow } = require("electron");
const fs = require("fs");
const path = require("path");

const OUT = path.join(__dirname, "..", "..", "docs", "assets");
const DIST = path.join(__dirname, "..", "..", "adapters", "eagle-plugin", "dist", "index.html");
const QUERY = process.env.SHOT_QUERY || "soft pastel gradient poster";

app.commandLine.appendSwitch("disable-features", "CalculateNativeWinOcclusion");
app.commandLine.appendSwitch("disable-renderer-backgrounding");
app.commandLine.appendSwitch("disable-backgrounding-occluded-windows");
app.on("window-all-closed", () => {}); // each shot closes its window; the script decides when to quit

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function shoot(theme, locale, step, file) {
  const win = new BrowserWindow({
    width: 920, height: 620, show: true, useContentSize: true,
    webPreferences: { backgroundThrottling: false, preload: path.join(__dirname, "preload.js"), contextIsolation: false, additionalArguments: ["--mock-mode=plugin", `--mock-theme=${theme}`, `--mock-locale=${locale}`, "--mock-demo=1"] },
  });
  const ev = (code) => win.webContents.executeJavaScript(code, true);
  await win.loadFile(DIST);
  await sleep(1800);
  await step(win, ev);
  const dbg = win.webContents.debugger;
  dbg.attach("1.3");
  win.show(); win.focus();
  await sleep(700);
  const shot = await Promise.race([dbg.sendCommand("Page.captureScreenshot", { format: "png" }), new Promise((_, rej) => setTimeout(() => rej(new Error("capture timeout")), 8000))]);
  fs.mkdirSync(path.dirname(path.join(OUT, file)), { recursive: true });
  fs.writeFileSync(path.join(OUT, file), Buffer.from(shot.data, "base64"));
  console.log("wrote", file);
  win.destroy();
}

const search = async (win, ev) => {
  await ev(`document.querySelector("input").focus()`);
  win.webContents.insertText(QUERY);
  await sleep(200);
  for (const type of ["keyDown", "keyUp"]) win.webContents.sendInputEvent({ type, keyCode: "Enter" });
  await sleep(3200);
};
const settings = async (win, ev) => {
  await ev(`document.querySelector("[aria-label]").click && [...document.querySelectorAll("button")].find((b) => /settings|设置/i.test(b.getAttribute("aria-label") || ""))?.click()`);
  await sleep(2200);
};

// Store covers: the real search window in each locale Eagle's Plugin Center asks for, with a query written in that language.
const COVER_QUERY = { en: "soft pastel gradient poster", zh_CN: "柔和的粉彩渐变海报", zh_TW: "柔和的粉彩漸層海報", ja_JP: "やわらかいパステルのグラデーションポスター" };

// README boards with real search results. REAL_RESULTS is a JSON file {zh: [...], en: [...]} of {id, name, score, thumbnailURL}.
const REAL_QUERY = { zh: "复古手绘海报", en: "retro hand-drawn poster" };

app.whenReady().then(async () => {
  if (process.env.SHOT_SET === "real") {
    const real = JSON.parse(fs.readFileSync(process.env.REAL_RESULTS, "utf8"));
    for (const lang of ["zh", "en"]) {
      for (const [theme, tag] of [["DARK", "dark"], ["LIGHT", "light"]]) {
        const step = async (win, ev) => {
          await ev(`window.__REAL_ITEMS__ = ${JSON.stringify(real[lang])}`);
          await ev(`document.querySelector("input").focus()`);
          win.webContents.insertText(REAL_QUERY[lang]);
          await sleep(200);
          for (const type of ["keyDown", "keyUp"]) win.webContents.sendInputEvent({ type, keyCode: "Enter" });
          await sleep(4200);
        };
        await shoot(theme, lang === "zh" ? "zh_CN" : "en", step, `real/${tag}-${lang}.png`);
      }
    }
    app.exit(0);
    return;
  }
  // The index button in each state (SHOT_SET=index). The preload answers /index and /index/status with window.__INDEX__.
  if (process.env.SHOT_SET === "index") {
    const base = { total: 924, todo: 0, embedded: 0, failed: 0, removed: 0, reason: null, error: null, finished_at: null };
    const states = {
      running: { ...base, state: "running", todo: 40, embedded: 12 },
      done: { ...base, state: "done", todo: 5, embedded: 5, finished_at: 1 },
      failed: { ...base, state: "failed", reason: "eagle", error: "connection refused", finished_at: 1 },
    };
    const sets = (process.env.SHOT_ARGS || "DARK:zh_CN,LIGHT:en").split(",").map((s) => s.split(":"));
    const width = process.env.SHOT_WIDTH ? Number(process.env.SHOT_WIDTH) : 0;
    for (const [theme, locale] of sets) {
      for (const [name, status] of Object.entries(states)) {
        const step = async (win, ev) => {
          if (width) win.setContentSize(width, 480);
          await ev(`window.__INDEX__ = ${JSON.stringify(status)}; document.querySelector(".index-btn").click()`);
          await sleep(2400);
        };
        await shoot(theme, locale, step, `index/${theme.toLowerCase()}-${locale}-${name}${width ? "-" + width : ""}.png`);
      }
    }
    app.exit(0);
    return;
  }
  if (process.env.SHOT_SET === "covers") {
    // SHOT_LOCALE limits the run to one locale (a slow machine may not finish all four inside a deadline).
    for (const [locale, text] of Object.entries(COVER_QUERY).filter(([l]) => !process.env.SHOT_LOCALE || l === process.env.SHOT_LOCALE)) {
      const typeQuery = async (win, ev) => {
        // REAL_RESULTS (a JSON file keyed by locale) swaps in real, already blurred results; without it the covers use generated demo art.
        if (process.env.REAL_RESULTS) await ev(`window.__REAL_ITEMS__ = ${JSON.stringify(JSON.parse(fs.readFileSync(process.env.REAL_RESULTS, "utf8"))[locale])}`);
        await ev(`document.querySelector("input").focus()`);
        win.webContents.insertText(text);
        await sleep(200);
        for (const type of ["keyDown", "keyUp"]) win.webContents.sendInputEvent({ type, keyCode: "Enter" });
        await sleep(3200);
      };
      await shoot("LIGHT", locale, typeQuery, `store/cover-${locale}.png`);
    }
    app.exit(0);
    return;
  }
  // README boards: the same search in Chinese, so the Chinese README shows the Chinese window.
  const zhSearch = async (win, ev) => {
    await ev(`document.querySelector("input").focus()`);
    win.webContents.insertText("柔和的粉彩渐变海报");
    await sleep(200);
    for (const type of ["keyDown", "keyUp"]) win.webContents.sendInputEvent({ type, keyCode: "Enter" });
    await sleep(3200);
  };
  await shoot("DARK", "zh_CN", zhSearch, "screenshot-search-dark-zh.png");
  await shoot("LIGHT", "zh_CN", zhSearch, "screenshot-search-light-zh.png");
  await shoot("DARK", "en", search, "screenshot-search-dark.png");
  await shoot("LIGHT", "en", search, "screenshot-search-light.png");
  await shoot("DARK", "en", settings, "screenshot-settings.png");
  app.exit(0);
});
