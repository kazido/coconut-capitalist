---
name: ui-design
description: The owner's UI design philosophy for the Coconut Capitalist app (fixed centred grid, equal-sized controls, expandables, 16-colour pixel palette, Silkscreen + Pixelify fonts, ornate pixel borders). Use before building or changing ANY app page, component or stylesheet.
---

# Building UI for the app

Read `docs/UI.md` first: it is the whole philosophy and the final checklist. In short:

1. **Fixed grid, centred.** Set sizes on the 4px scale, a centred max-width column, one page size. Nothing stretches or flexes to fill.
2. **Equal and symmetrical.** Controls in a row: same height, equal columns, same gaps.
3. **Hide clutter in expandables** (one open at a time); **one primary action** per view; long lists are kind + item menus.
4. **16-colour palette only** (`--c0..--c15`); semantic tokens only in pages. Square corners, hard shadows, no glow/blur/gradients.
5. **Pixel frames** (9-slice sprites from `art/`, `--pixel` until they land). **Silkscreen** titles, **Pixelify Sans** body.
6. Reuse the kit (`SceneFrame`, `PhaserView`, `useKeys`/`Key`, `Icon`, motion, tokens). Every action has a key shown on screen.

Do not screenshot to check; the owner tests with `./play`. Finish with `npm --prefix app run check`.
When the owner changes a UI rule, update `docs/UI.md` in the same commit.
