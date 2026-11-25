// Copy the game's art (rendered by `python -m art.build` into ../art/out) into public/art, so the app works offline and never waits
// on Discord's CDN. Also writes src/art-manifest.json (name -> file) so the client knows which art exists without asking.
// The files are committed: a fresh checkout (or a Windows build) has the art without Python. Re-run after the art changes:
//   ../.venv/bin/python -m art.build   (from the repo root)   then   npm run export-art   (here)
import { copyFileSync, existsSync, mkdirSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const from = new URL("../../art/out/", import.meta.url).pathname;
const to = new URL("../public/art/", import.meta.url).pathname;
const manifest = new URL("../src/art-manifest.json", import.meta.url).pathname;

if (!existsSync(from)) {
  console.error(`No ${from}: render the art first (python -m art.build from the repo root).`);
  process.exit(1);
}
// Clear only the old top-level sprites: the folders (tiles/, chars/, islands/) come from scripts/make_tiles.py and other tools, so
// wiping the whole folder deleted the World's art once.
mkdirSync(to, { recursive: true });
for (const file of readdirSync(to)) {
  if (/\.(png|webp|gif)$/.test(file)) rmSync(join(to, file));
}
const names = {};
for (const file of readdirSync(from).sort()) {
  const match = file.match(/^([a-z0-9_]+)\.(png|webp|gif)$/);
  if (!match) continue; // contact sheets and folders stay behind
  copyFileSync(join(from, file), join(to, file));
  names[match[1]] = file;
}
writeFileSync(manifest, JSON.stringify(names, null, 0).replace(/,"/g, ',\n"') + "\n");
console.log(`Exported ${Object.keys(names).length} pictures into public/art`);
