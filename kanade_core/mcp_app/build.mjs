import esbuild from "esbuild";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const outDir = path.join(__dirname, "dist");
fs.mkdirSync(outDir, { recursive: true });

const built = await esbuild.build({
  entryPoints: [path.join(__dirname, "src", "app.js")],
  bundle: true,
  minify: true,
  format: "esm",
  target: ["es2020"],
  write: false,
});

const jsCode = built.outputFiles[0].text;
const cssCode = fs.readFileSync(path.join(__dirname, "src", "styles.css"), "utf-8");
const template = fs.readFileSync(path.join(__dirname, "src", "template.html"), "utf-8");

const singleHtml = template
  .replace("/*__INLINE_CSS__*/", () => cssCode)
  .replace("/*__INLINE_JS__*/", () => jsCode.replace(/<\/script/gi, "<\\/script"));

const outFile = path.join(outDir, "kanade_console.html");
fs.writeFileSync(outFile, singleHtml, "utf-8");
console.log(`Built single-file MCP App: ${outFile} (${(Buffer.byteLength(singleHtml) / 1024).toFixed(1)} KB)`);
