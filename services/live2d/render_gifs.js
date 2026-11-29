/**
 * Offline Deterministic Live2D -> High-Quality GIF Batch Renderer for Kanade (宵崎奏)
 *
 * Usage:
 *   node render_gifs.js --only wave,shy,smile   (render subset + preview contact sheet)
 *   node render_gifs.js                         (render all 18 motions + full contact sheet)
 *   node render_gifs.js --zoom 2.10 --top 0.055 (tune portrait framing)
 */

const express = require("express");
const path = require("path");
const fs = require("fs");
const os = require("os");
const { execFileSync } = require("child_process");
const { chromium } = require("playwright");

const ROOT = __dirname;
const CATALOG_PATH = path.join(ROOT, "motions_catalog.json");
const OUT_DIR = path.join(ROOT, "assets", "motions");
const PREVIEW_DIR = path.join(ROOT, "assets", "previews");

function parseArgs() {
  const args = process.argv.slice(2);
  const opts = { only: null, zoom: 2.10, top: 0.055, bg: "bg25.webp", force: true };
  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--only" && args[i + 1]) opts.only = args[++i].split(",").map(s => s.trim()).filter(Boolean);
    else if (args[i] === "--zoom" && args[i + 1]) opts.zoom = Number(args[++i]);
    else if (args[i] === "--top" && args[i + 1]) opts.top = Number(args[++i]);
    else if (args[i] === "--bg" && args[i + 1]) opts.bg = args[++i];
    else if (args[i] === "--skip-existing") opts.force = false;
  }
  return opts;
}

function encodeGifWithFfmpeg(framesDir, fps, gifPath) {
  const palettePath = path.join(framesDir, "palette.png");
  const pattern = path.join(framesDir, "frame_%04d.png");

  // Pass 1: generate optimal per-clip 192-color palette (stable static bg + sharp character)
  execFileSync("ffmpeg", [
    "-y", "-v", "error",
    "-framerate", String(fps),
    "-i", pattern,
    "-vf", "palettegen=max_colors=192:stats_mode=diff:reserve_transparent=0",
    palettePath,
  ], { stdio: "inherit" });

  // Pass 2: clean Bayer dithering + rectangle diff optimization for compact QQ-friendly GIFs
  execFileSync("ffmpeg", [
    "-y", "-v", "error",
    "-framerate", String(fps),
    "-i", pattern,
    "-i", palettePath,
    "-lavfi", "paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
    "-loop", "0",
    gifPath,
  ], { stdio: "inherit" });
}

function makeContactSheet(previewPngs, sheetPath) {
  if (!previewPngs.length) return;
  const cols = Math.min(6, previewPngs.length);
  const rows = Math.ceil(previewPngs.length / cols);
  const inputs = [];
  for (const p of previewPngs) {
    inputs.push("-i", p);
  }
  const filter = previewPngs.map((_, i) => `[${i}:v]scale=256:256[v${i}]`).join(";") +
    ";" + previewPngs.map((_, i) => `[v${i}]`).join("") +
    `xstack=inputs=${previewPngs.length}:layout=` +
    previewPngs.map((_, i) => `${(i % cols) * 256}_${Math.floor(i / cols) * 256}`).join("|") +
    `:fill=0x161522`;

  if (previewPngs.length === 1) {
    fs.copyFileSync(previewPngs[0], sheetPath);
    return;
  }
  execFileSync("ffmpeg", [
    "-y", "-v", "error",
    ...inputs,
    "-filter_complex", filter,
    sheetPath,
  ], { stdio: "inherit" });
}

async function main() {
  const opts = parseArgs();
  const catalog = JSON.parse(fs.readFileSync(CATALOG_PATH, "utf-8"));
  const W = catalog.canvas.width || 384;
  const H = catalog.canvas.height || 384;
  const FPS = catalog.canvas.fps || 16;

  fs.mkdirSync(OUT_DIR, { recursive: true });
  fs.mkdirSync(PREVIEW_DIR, { recursive: true });

  const targets = opts.only
    ? catalog.motions.filter(m => opts.only.includes(m.id))
    : catalog.motions;

  if (!targets.length) {
    console.error("No matching motions in catalog.");
    process.exit(1);
  }

  // Start temporary local static server on ephemeral port 0 (zero port conflict!)
  const app = express();
  app.use(express.static(path.join(ROOT, "public")));
  const server = await new Promise((resolve) => {
    const s = app.listen(0, "127.0.0.1", () => resolve(s));
  });
  const port = server.address().port;
  console.log(`[Renderer] Local static server on 127.0.0.1:${port} | targets=${targets.length} | ${W}x${H}@${FPS}fps`);

  const browser = await chromium.launch({
    args: ["--use-gl=angle", "--enable-unsafe-swiftshader"],
  });

  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), "kanade_l2d_"));
  const previewPngs = [];

  try {
    const ctx = await browser.newContext({
      viewport: { width: W, height: H },
      deviceScaleFactor: 1,
    });
    const page = await ctx.newPage();
    page.on("console", m => console.log("[page]", m.text()));
    page.on("pageerror", e => console.error("[pageerror]", e.message));

    const url = `http://127.0.0.1:${port}/render_kanade.html?w=${W}&h=${H}&bg=${encodeURIComponent(opts.bg)}`;
    await page.goto(url, { waitUntil: "load" });
    await page.waitForFunction("window.__ready === true || Boolean(window.__error)", null, { timeout: 60000 });
    const bootErr = await page.evaluate(() => window.__error || "");
    if (bootErr) throw new Error("Renderer boot failed: " + bootErr);

    await page.evaluate(({ z, t }) => window.setFraming(z, t), { z: opts.zoom, t: opts.top });

    for (const item of targets) {
      const gifPath = path.join(OUT_DIR, `${item.id}.gif`);
      const previewPath = path.join(PREVIEW_DIR, `${item.id}.png`);
      if (!opts.force && fs.existsSync(gifPath) && fs.existsSync(previewPath)) {
        console.log(`[Skip] ${item.id} (${item.label}) already exists`);
        previewPngs.push(previewPath);
        continue;
      }

      const t0 = Date.now();
      const motionFile = path.join(ROOT, "public", "models", "kanade", "motions", `${item.motion}.motion3.json`);
      const facialFile = path.join(ROOT, "public", "models", "kanade", "facial", `${item.facial}.motion3.json`);
      const motionUrl = fs.existsSync(motionFile) ? `models/kanade/motions/${item.motion}.motion3.json` : null;
      const facialUrl = fs.existsSync(facialFile) ? `models/kanade/facial/${item.facial}.motion3.json` : null;

      if (!motionUrl) console.warn(`[Warn] Missing motion file for ${item.id}: ${motionFile}`);
      if (!facialUrl) console.warn(`[Warn] Missing facial file for ${item.id}: ${facialFile}`);

      const clip = await page.evaluate(
        (cfg) => window.renderClip(cfg),
        { motionUrl, facialUrl, fps: FPS, duration: item.duration || 2.2 }
      );

      const clipDir = path.join(tmpRoot, item.id);
      fs.mkdirSync(clipDir, { recursive: true });
      for (let i = 0; i < clip.frames.length; i++) {
        const buf = Buffer.from(clip.frames[i], "base64");
        fs.writeFileSync(path.join(clipDir, `frame_${String(i).padStart(4, "0")}.png`), buf);
      }

      // Save peak representative frame (~38% into clip) for visual QA contact sheet
      const peakIdx = Math.min(clip.frames.length - 1, Math.floor(clip.frames.length * 0.38));
      fs.copyFileSync(path.join(clipDir, `frame_${String(peakIdx).padStart(4, "0")}.png`), previewPath);
      previewPngs.push(previewPath);

      encodeGifWithFfmpeg(clipDir, FPS, gifPath);
      const kb = (fs.statSync(gifPath).size / 1024).toFixed(1);
      const sec = ((Date.now() - t0) / 1000).toFixed(2);
      console.log(`[OK] ${item.id.padEnd(11)} (${item.label}) | ${clip.frameCount}f ${clip.duration}s | ${kb} KB | ${sec}s`);
    }

    const sheetPath = path.join(PREVIEW_DIR, opts.only ? "sample_sheet.png" : "all_motions_sheet.png");
    makeContactSheet(previewPngs, sheetPath);
    console.log(`[Sheet] Saved contact sheet: ${sheetPath}`);
  } finally {
    await browser.close();
    server.close();
    fs.rmSync(tmpRoot, { recursive: true, force: true });
  }
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
