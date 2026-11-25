// The talk box: shared by the island scenes and the grid (people talking).
import { useEffect, useLayoutEffect, useState } from "preact/hooks";
import { KeyButton, useKeys } from "../ui/keys";
import { tileUrl } from "./tiles";

/** The talk box: the bottom quarter of the screen, the person's portrait on the left, the line typed out (Space finishes it, then
 * moves on). With Low effects the line shows at once. */
export function Dialogue({ name, portrait, line, last, typing, leaving, onNext, onClose }: {
  name: string; portrait: string; line: string; last: boolean; typing: boolean; leaving: boolean; onNext: () => void; onClose: () => void;
}) {
  const [shown, setShown] = useState(typing ? 0 : line.length);
  // The box stays mounted across a speaker's lines (no pop-up again), so each new line restarts the typing here.
  useLayoutEffect(() => setShown(typing ? 0 : line.length), [line]);
  useEffect(() => {
    if (shown >= line.length) return;
    const t = setTimeout(() => setShown((n) => Math.min(line.length, n + 2)), 22);
    return () => clearTimeout(t);
  }, [shown, line]);
  const done = shown >= line.length;
  const next = () => (done ? onNext() : setShown(line.length));
  useKeys("Talking", [
    { keys: ["space", "enter", "e"], label: "Next", run: next },
    { keys: ["escape"], label: "Stop talking", run: onClose },
  ], { modal: true, active: !leaving });
  return (
    <div class={`world-dialogue ${leaving ? "fade-out" : "fade-in"}`} onClick={next}>
      <div class="world-dialogue-portrait">
        <img src={tileUrl(portrait)} alt="" onError={(e) => { (e.target as HTMLImageElement).src = tileUrl("npc"); }} />
      </div>
      <div class="world-dialogue-text">
        <div class="world-dialogue-name display">{name}</div>
        <p>{line.slice(0, shown)}<span class="world-dialogue-rest">{line.slice(shown)}</span></p>
        <div class="world-dialogue-next">{done && <KeyButton k="space" class="small">{last ? "Goodbye" : "Next"}</KeyButton>}</div>
      </div>
    </div>
  );
}
