# art/: the emoji/sprite pipeline and the pack importer

Run everything from the repo root with `.venv/bin/python -m art.<module>`.

| Folder / file | What it is |
|---|---|
| `build.py`, `review.py` | Render sprites to `out/` (git-ignored); `review` makes a contact sheet of named sprites. |
| `sprite.py`, `palette.py`, `draw.py` | The core: sprite loading, the 16-colour palette, the `Canvas` drawing helper. |
| `fx/` | Looks applied to sprites: `rarity_style` (rarity frames), `wisp`, `flame` (pet wisps), `shine`, `restyle`. |
| `tools/` | One-shot utilities: `import_packs` (third-party packs to game art), `extract`, `bars_from_pack`. |
| `gen/` | Scripts that generated the hand-drawn sprite sets (they write `sprites/*.toml`). |
| `sprites/`, `sources/`, `mappings/`, `*.toml` | The sprite data (hand-drawn, extracted, third-party mappings, palette, wisps, portraits). |
| `packs/` | Unzipped third-party packs (git-ignored: their licences forbid re-sharing). Made by `tools/import_packs.py`. |

## Third-party pixel packs (`python -m art.tools.import_packs`)
Unzips the packs from `~/Downloads/pixel art packs/` into `art/packs/` and writes the cut-out pieces the game uses into `app/public/`
(committed): fantasy_ [version 2.0] forest tiles and resources (world tiles), Pixel RPG Cursors Lite (the busy hourglass), Dark Ages UI
(the whole UI skin: panels, buttons, tiles, the dialogue frame, parchment). To swap a tree or ore variant, edit `PICKS` in `tools/import_packs.py` and re-run.
