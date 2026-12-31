// Copies the web app into www/ so it's bundled inside the native app.
import { cpSync, mkdirSync, rmSync } from "node:fs";
rmSync("www", { recursive: true, force: true });
mkdirSync("www", { recursive: true });
const files = ["index.html", "icon-180.png", "icon-192.png", "icon-512.png", "manifest.webmanifest", "fonts", "privacy.html", "room.jpg", "dice1.wav", "dice2.wav", "dice3.wav", "sound-licence.txt", "firebase-app-compat.js", "firebase-database-compat.js"];
for (const f of files) cpSync(`../../docs/barboot/${f}`, `www/${f}`, { recursive: true });
console.log(`copied ${files.length} items`);
