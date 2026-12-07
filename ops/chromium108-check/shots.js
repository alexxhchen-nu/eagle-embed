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
  fs.mkdirSync(OUT, { recursive: true });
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

app.whenReady().then(async () => {
  await shoot("DARK", "en", search, "screenshot-search-dark.png");
  await shoot("LIGHT", "en", search, "screenshot-search-light.png");
  await shoot("DARK", "en", settings, "screenshot-settings.png");
  app.exit(0);
});
