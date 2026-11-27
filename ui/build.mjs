import esbuild from "esbuild";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const srcDir = path.join(__dirname, "src");
const distDir = path.join(__dirname, "dist");

fs.mkdirSync(distDir, { recursive: true });

const jsResult = await esbuild.build({
  entryPoints: [path.join(srcDir, "main.ts")],
  bundle: true,
  minify: true,
  format: "iife",
  target: ["es2022"],
  platform: "browser",
  write: false,
  logLevel: "info",
});

const cssResult = await esbuild.build({
  entryPoints: [path.join(srcDir, "styles.css")],
  bundle: true,
  minify: true,
  write: false,
  logLevel: "info",
});

const jsCode = jsResult.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
const cssCode = cssResult.outputFiles[0].text.replace(/<\/style/gi, "<\\/style");

const template = fs.readFileSync(path.join(srcDir, "index.html"), "utf8");
// Use replacer functions so $-patterns inside bundled JS/CSS (e.g. "$&", "$`" in zod)
// are never interpreted as String.prototype.replace substitution tokens.
const finalHtml = template
  .replace("<!-- __INLINE_CSS__ -->", () => `<style>${cssCode}</style>`)
  .replace("<!-- __INLINE_JS__ -->", () => `<script>${jsCode}</script>`);

if (finalHtml.includes("<!-- __INLINE_")) {
  throw new Error("Build verification failed: unexpanded inline placeholder remained in app.html");
}

const scriptOpen = "<script>";
const scriptClose = "</script>";
const scriptStart = finalHtml.indexOf(scriptOpen);
const scriptEnd = finalHtml.indexOf(scriptClose, scriptStart + scriptOpen.length);
if (
  scriptStart === -1 ||
  scriptEnd === -1 ||
  finalHtml.indexOf(scriptOpen, scriptStart + scriptOpen.length) !== -1 ||
  finalHtml.indexOf(scriptClose, scriptEnd + scriptClose.length) !== -1
) {
  throw new Error("Build verification failed: expected exactly one inline <script>...</script> block");
}

const extractedJs = finalHtml.slice(scriptStart + scriptOpen.length, scriptEnd);
// Parse the exact inlined script to guarantee valid JS syntax before writing dist/app.html
new vm.Script(extractedJs, { filename: "ui/dist/app.html#<script>" });

const outPath = path.join(distDir, "app.html");
fs.writeFileSync(outPath, finalHtml, "utf8");
const bytes = Buffer.byteLength(finalHtml, "utf8");
console.log(`Built ${outPath} (${(bytes / 1024).toFixed(1)} KiB) — JS syntax verified`);
