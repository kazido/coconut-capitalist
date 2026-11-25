// Bundled fonts (@fontsource, latin only): the app never fetches a font from the internet, so it looks the same offline and in
// the Mac app. A "pairing" is one display font (titles, big numbers, buttons) + one body font (everything you read).
// The owner picks one on the type sheet (Settings > Type sheet); the choice is the `fonts` setting.
import "@fontsource/silkscreen/latin-400.css";
import "@fontsource/silkscreen/latin-700.css";
import "@fontsource/pixelify-sans/latin-400.css";
import "@fontsource/pixelify-sans/latin-500.css";
import "@fontsource/pixelify-sans/latin-700.css";
import "@fontsource/lilita-one/latin-400.css";
import "@fontsource/fredoka/latin-500.css";
import "@fontsource/fredoka/latin-600.css";
import "@fontsource/baloo-2/latin-700.css";
import "@fontsource/baloo-2/latin-800.css";
import "@fontsource/nunito/latin-400.css";
import "@fontsource/nunito/latin-600.css";
import "@fontsource/nunito/latin-800.css";
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-600.css";
import "@fontsource/inter/latin-700.css";

export interface Pairing {
  id: string;
  name: string;
  feel: string;
  display: string; // CSS font-family
  displayWeight: number;
  body: string;
}

export const PAIRINGS: Pairing[] = [
  // Monogram (datagoblin, CC0) is the app's one font: @font-face lives in theme/tokens.css, so nothing to import here.
  { id: "monogram", name: "Monogram", feel: "One pixel font for everything: titles at 32/48px, body at 16px",
    display: '"Monogram"', displayWeight: 400, body: '"Monogram"' },
  { id: "silkscreen-pixelify", name: "Silkscreen + Pixelify Sans", feel: "All pixel: Silkscreen for titles and labels, Pixelify Sans for everything you read",
    display: '"Silkscreen"', displayWeight: 700, body: '"Pixelify Sans"' },
  { id: "pixelify-nunito", name: "Pixelify Sans + Nunito", feel: "Cozy pixel: titles match the pixel art, body text stays soft and easy",
    display: '"Pixelify Sans"', displayWeight: 700, body: '"Nunito"' },
  { id: "lilita-nunito", name: "Lilita One + Nunito", feel: "Chunky cartoon: loud, bold titles, friendly rounded body",
    display: '"Lilita One"', displayWeight: 400, body: '"Nunito"' },
  { id: "fredoka-inter", name: "Fredoka + Inter", feel: "Soft and modern: bubbly titles, crisp neutral body",
    display: '"Fredoka"', displayWeight: 600, body: '"Inter"' },
  { id: "baloo-inter", name: "Baloo 2 + Inter", feel: "Playful and clean: heavy round titles, the most readable body",
    display: '"Baloo 2"', displayWeight: 800, body: '"Inter"' },
];

export const DEFAULT_PAIRING = "monogram"; // the owner chose Monogram for everything (docs/UI.md); old pairs stay as options

export const pairing = (id: string): Pairing => PAIRINGS.find((p) => p.id === id) ?? PAIRINGS[0];

/** Put a pairing on the page: every style uses var(--font-display) / var(--font-body). */
export function applyFonts(id: string, root: HTMLElement = document.documentElement): void {
  const p = pairing(id);
  root.style.setProperty("--font-display", `${p.display}, system-ui, sans-serif`);
  root.style.setProperty("--font-display-weight", String(p.displayWeight));
  root.style.setProperty("--font-body", `${p.body}, system-ui, -apple-system, "Segoe UI", sans-serif`);
}
