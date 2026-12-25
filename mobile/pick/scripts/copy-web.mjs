// Copies the web app into www/ so it's bundled inside the native app.
import { mkdirSync, copyFileSync, rmSync } from "node:fs";
const src = "../../docs", files = "index.html manifest.webmanifest icon-180.png icon-192.png icon-512.png logo.png".split(" ");
rmSync("www", { recursive: true, force: true });
mkdirSync("www", { recursive: true });
for (const f of files) copyFileSync(`${src}/${f}`, `www/${f}`);
console.log(`copied ${files.length} files from ${src}`);
