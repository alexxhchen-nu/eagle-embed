// Renders assets/readme/source/hero-layout.{en,zh}.svg (with the transparent subject) to assets/readme/hero.{en,zh}.png at 2x, in headless Chromium via Electron.
//   pwsh -NoProfile -File ops\render-hero.ps1
const { app, BrowserWindow } = require("electron");
const fs = require("fs");
const path = require("path");

const SRC = process.env.HERO_SRC_DIR || path.join(__dirname, "..", "assets", "readme", "source"); // HERO_SRC_DIR: a folder holding a render-ready copy (subject inlined)
const OUT = path.join(__dirname, "..", "assets", "readme");
const JOBS = [
  { svg: process.env.HERO_SVG_EN || "hero-layout.en.svg", png: "hero.en.png", w: 1200, h: 400 },
  { svg: process.env.HERO_SVG_ZH || "hero-layout.zh.svg", png: "hero.zh.png", w: 1200, h: 400 },
];

app.commandLine.appendSwitch("disable-features", "CalculateNativeWinOcclusion");
app.commandLine.appendSwitch("force-device-scale-factor", "2");
app.disableHardwareAcceleration();

app.on("window-all-closed", () => {}); // each job closes its window; the script decides when to quit
app.whenReady().then(async () => {
  for (const j of JOBS) {
    const win = new BrowserWindow({ width: j.w, height: j.h, show: false, useContentSize: true, transparent: true, frame: false, webPreferences: { backgroundThrottling: false, offscreen: true } });
    const html = `<html><body style="margin:0;background:transparent"><img id="i" src="file:///${path.join(SRC, j.svg).replace(/\\/g, "/")}" width="${j.w}" height="${j.h}" style="display:block"></body></html>`;
    await win.loadURL("data:text/html;base64," + Buffer.from(html).toString("base64"), { baseURLForDataURL: "file:///" + SRC.replace(/\\/g, "/") + "/" });
    await new Promise((r) => setTimeout(r, 1200));
    const img = await win.webContents.capturePage();
    fs.writeFileSync(path.join(OUT, j.png), img.toPNG());
    console.log("wrote", j.png, img.getSize());
    win.destroy();
  }
  app.exit(0);
});
