import esbuild from "esbuild";
import fs from "node:fs";
import path from "node:path";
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
const finalHtml = template
  .replace("<!-- __INLINE_CSS__ -->", `<style>${cssCode}</style>`)
  .replace("<!-- __INLINE_JS__ -->", `<script>${jsCode}</script>`);

const outPath = path.join(distDir, "app.html");
fs.writeFileSync(outPath, finalHtml, "utf8");
const bytes = Buffer.byteLength(finalHtml, "utf8");
console.log(`Built ${outPath} (${(bytes / 1024).toFixed(1)} KiB)`);
