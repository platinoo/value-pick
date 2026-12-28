// Copies the web app into www/ so it's bundled inside the native app.
import { cpSync, mkdirSync, rmSync } from "node:fs";
rmSync("www", { recursive: true, force: true });
mkdirSync("www", { recursive: true });
const files = ["index.html", "logo.png", "icon-180.png", "icon-192.png", "icon-512.png", "manifest.webmanifest", "fonts", "maplibre-gl.js", "maplibre-gl.css", "maplibre-LICENSE.txt"];
for (const f of files) cpSync(`../../fuel-app/public/${f}`, `www/${f}`, { recursive: true });
console.log(`copied ${files.length} items`);
