# UI design philosophy (the owner's decisions, 2026-11-25)

Status: law for every app page. The goal: a polished retro pixel-art system for a tropical trading game, not a glowy "corporate/AI/sci-fi" UI. (Revised 2026-11-25: the owner
dropped the wood-brown look; the UI is now the Dark Ages UI pack: charcoal and tan with honey-gold trim and powder blue.)

## Layout
- **Fixed grid, centred.** Controls and tiles have set sizes on the 4px spacing scale (`--s1..--s7`). Content sits in a centred,
  max-width column; extra window space becomes margin. Never a box that flexes or stretches to fill.
- **Same dimensions, symmetrical, evenly divided.** Controls in a row are the same height and share the row equally (equal grid
  columns, `repeat(n, 1fr)` of fixed-size units). Same gap everywhere (`--s3` inside groups, `--s5` between).
- **A page does not resize when its content changes** (a tab, a filter): the page has one fixed size.
- **No mouse scrolling, ever** (owner, 2026-11-25). Any list, grid or info that does not fit is paginated: a pager at the TOP of the page (next to its
  title: `‹ 2/5 ›`, mouse only; no paging keys). No `overflow: auto/scroll` on content.

## Clutter
- **Expandables by default.** Secondary info and rarely used options live in collapsible sections, one open at a time.
- **One primary action per view.** One obvious main button (gold); everything else is a menu, a key or inside an expandable.
- Long lists are menus (kind, then item), never a wall of buttons. No counts and badges nobody asked for.

## Pixel look
- **Palette: 16 colours** (`--c0..--c15` in `app/src/theme/tokens.css`). No other hex in a page or stylesheet; semantic tokens
  (`--panel`, `--accent`, `--r1..r7`) point into the palette. Scene art and area tints are the only exceptions.
- **Square corners** (all radii are 0), **hard offset shadows**, no blur, no glow, no gradients on UI chrome.
- **Ornate border sprites:** panels, buttons, menus and tiles are framed with 9-slice pixel borders cut from the Dark Ages UI pack (`art/tools/import_packs.py`,
  `npm run export-ui` -> `app/public/ui`, used through CSS `border-image`): tan rims, gold for open/primary, tier-coloured rims on tiles.
- Whole-pixel art scaling only (`image-rendering: pixelated`, integer multiples).

## Type
- **Monogram** (datagoblin, CC0; `app/public/fonts/monogram.ttf`) for everything: scale `--t-xs/--t-sm` 16px (labels), `--t-md` 32px (body text, `--t-lg/--t-xl` 48px, `--t-2xl` 64px (titles) (whole 16px multiples, `-webkit-font-smoothing: none`). Monogram is small for its em size, so a bare 16px body reads tiny. Set in `--font-display` and `--font-body` (`theme/tokens.css`, `theme/fonts.ts`). Silkscreen and Pixelify Sans stay as type-sheet options only.
  Sizes in whole steps of the type scale, never fractional.

## Interaction
- Every action has a key, shown on screen with the `Key` component, instead of an extra button where possible.
- Effects are skippable with Low effects; no motion that is not feedback.

## Checklist before a page is done
Fixed size? Centred column? Equal controls? Anything that could be an expandable? One primary action? Only palette colours?
