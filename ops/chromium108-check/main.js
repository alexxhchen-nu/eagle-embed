// Loads the BUILT Eagle plugin in Electron 22.3.7, the same Chromium 108 Eagle 4.0 runs, with a mocked `eagle` global,
// opens the settings dialog and measures it with real input. A headless Chromium of today renders what Eagle drops or
// lays out differently, so this is the check that can show an Eagle-only layout bug.
//
//   pwsh -NoProfile -File ops\chromium108-check\run.ps1            # all setups, exits 1 when any measurement fails
//
// Single run: electron ops/chromium108-check <file|plugin> <DARK|LIGHT> <width> <height> <screenshotPrefix>
const { app, BrowserWindow } = require("electron");
const fs = require("fs");
const path = require("path");

const args = process.argv.slice(2).filter((a) => !a.startsWith("--") && !/(chromium108-check|main\.js)$/.test(a));
const [mode = "plugin", theme = "DARK", w = "920", h = "620", out = path.join(__dirname, "out")] = args;
// C108_DIST points the check at an unpacked .eagleplugin instead of the build folder (see ops/package-release.ps1).
const DIST = process.env.C108_DIST ? path.join(process.env.C108_DIST, "index.html") : path.join(__dirname, "..", "..", "adapters", "eagle-plugin", "dist", "index.html");

// Without these the window counts as covered, Chromium stops painting and every capture comes back empty.
app.commandLine.appendSwitch("disable-features", "CalculateNativeWinOcclusion");
app.commandLine.appendSwitch("disable-renderer-backgrounding");
app.commandLine.appendSwitch("disable-backgrounding-occluded-windows");

app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width: +w, height: +h, show: true, useContentSize: true,
    webPreferences: { backgroundThrottling: false, preload: path.join(__dirname, "preload.js"), contextIsolation: false, nodeIntegration: false, additionalArguments: [`--mock-mode=${mode}`, `--mock-theme=${theme}`] },
  });
  const ev = (code) => win.webContents.executeJavaScript(code, true);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  await win.loadFile(DIST);
  await sleep(1500);
  await ev(`document.querySelector("[aria-label='设置']").click()`);
  await sleep(1800);

  const m = JSON.parse(await ev(`(() => {
    const s = document.querySelector(".settings-scroll");
    const sr = s.getBoundingClientRect();
    const outside = [];
    for (const e of s.querySelectorAll("*")) {
      const r = e.getBoundingClientRect();
      if (!(r.width > 0 && (r.right > sr.right + 0.5 || r.left < sr.left - 0.5))) continue;
      // Not a problem when an ancestor inside the box clips it (a sliding progress block inside its overflow:hidden track).
      let clipped = false;
      for (let a = e.parentElement; a && a !== s; a = a.parentElement) {
        const ar = a.getBoundingClientRect();
        if (getComputedStyle(a).overflowX !== "visible" && ar.left >= sr.left - 0.5 && ar.right <= sr.right + 0.5) { clipped = true; break; }
      }
      if (!clipped) outside.push(e.tagName + "." + String(e.className).slice(0, 28));
    }
    const bar = document.querySelector(".lg-modal-bar").getBoundingClientRect();
    return JSON.stringify({
      chrome: navigator.userAgent.match(/Chrome\\/[\\d.]+/)[0],
      clientW: s.clientWidth, scrollW: s.scrollWidth, barBottom: Math.round(bar.bottom), boxTop: Math.round(sr.top), outside,
      docWider: document.scrollingElement.scrollWidth > document.scrollingElement.clientWidth,
    });
  })()`));

  // Real input: sideways wheel and shift+wheel over the box, then keyboard focus on every control. Neither may move it sideways.
  const c = JSON.parse(await ev(`(() => { const r = document.querySelector(".settings-scroll").getBoundingClientRect(); return JSON.stringify({ x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) }); })()`));
  for (const d of [{ deltaX: 300, deltaY: 0 }, { deltaX: 0, deltaY: 120, modifiers: ["shift"] }, { deltaX: -300, deltaY: 0 }]) {
    win.webContents.sendInputEvent({ type: "mouseWheel", x: c.x, y: c.y, ...d });
    await sleep(250);
  }
  m.scrollLeftAfterWheel = await ev(`document.querySelector(".settings-scroll").scrollLeft`);
  m.maxScrollLeftWhileFocusing = await ev(`(() => { const s = document.querySelector(".settings-scroll"); let max = 0; for (const el of s.querySelectorAll("button,input,select,[tabindex]")) { el.focus(); max = Math.max(max, s.scrollLeft); } return max; })()`);

  const failures = [];
  if (m.scrollW > m.clientW) failures.push(`scroll box is wider than itself (${m.scrollW} > ${m.clientW})`);
  if (m.outside.length) failures.push(`elements outside the box: ${m.outside.join(", ")}`);
  if (m.docWider) failures.push("the page itself scrolls sideways");
  if (m.scrollLeftAfterWheel !== 0) failures.push(`wheel moved the box sideways (${m.scrollLeftAfterWheel})`);
  if (m.maxScrollLeftWhileFocusing !== 0) failures.push(`keyboard focus moved the box sideways (${m.maxScrollLeftWhileFocusing})`);
  if (m.boxTop < m.barBottom) failures.push(`content starts above the title bar's bottom (${m.boxTop} < ${m.barBottom})`);
  const line = "RESULT " + JSON.stringify({ mode, theme, size: `${w}x${h}`, ...m, failures });
  console.log(line);
  // Electron is a GUI-subsystem exe and its stdout is not a pipe on Windows, so the runner reads the result from this file.
  if (process.env.C108_RESULT) fs.writeFileSync(process.env.C108_RESULT, line);

  const dbg = win.webContents.debugger;
  dbg.attach("1.3");
  win.show(); win.focus();
  await sleep(600);
  const shot = await Promise.race([dbg.sendCommand("Page.captureScreenshot", { format: "png" }), new Promise((_, rej) => setTimeout(() => rej(new Error("capture timeout")), 8000))]);
  fs.writeFileSync(`${out}-${mode}-${theme}-${w}x${h}.png`, Buffer.from(shot.data, "base64"));
  app.exit(failures.length ? 1 : 0);
});
