// The tool loadout (a menu tab): the five slots (one per world skill, plus the combat weapon) across the top, the tools you own for the picked slot
// as a grid below, and the picked tool's card with the one action, Equip. A smithed tool is two parts, each with its own tier, so
// it shows as "5/6" (working end / handle), never one tier, and its picture is drawn in those two tiers' colours by the server.
// Keys: arrows move in the grid, Space equips (slots are clicked: no keys needed just to look).
import { useEffect, useRef, useState } from "preact/hooks";
import { apiUrl, get, LoggedOut, post } from "../api";
import { PageHead, usePaged } from "../Sidebar";
import type { Item } from "../types";
import { Icon } from "../ui/Icon";
import { Key, useKeys } from "../ui/keys";

interface OwnedTool extends Item {
  instance_id: number; kind: string; base: number; trim: number; parts: string; quality: string; skill: string | null;
  power: number; equipped: boolean; art_url: string | null;
}

const SLOTS = [
  { skill: "foraging", label: "Axe", art: ["ui_skill_foraging"] },
  { skill: "mining", label: "Pickaxe", art: ["ui_skill_mining"] },
  { skill: "fishing", label: "Rod", art: ["ui_skill_fishing"] },
  { skill: "farming", label: "Can", art: ["ui_skill_farming"] },
  { skill: "combat", label: "Weapon", art: ["ui_weapon_sword"] }, // the weapon you fight with picks your combat class and skills
];

/** A tool's picture: its own two-tier colours when it is smithed, else the item's art. */
export function ToolArt({ tool, size }: { tool: OwnedTool; size: number }) {
  if (tool.art_url) return <img class="art" src={apiUrl() + tool.art_url} width={size} height={size} alt={tool.name} draggable={false} />;
  return <Icon art={tool.art} icon={tool.icon} size={size} title={tool.name} />;
}

let lastTools: OwnedTool[] | null = null; // shown at once when the tab opens again (then refreshed)

export function Tools({ onLoggedOut }: { onLoggedOut: () => void }) {
  const [tools, setToolsState] = useState<OwnedTool[] | null>(lastTools);
  const setTools = (t: OwnedTool[]) => setToolsState((lastTools = t));
  const [slot, setSlot] = useState(0);
  const [pick, setPick] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    get<{ tools: OwnedTool[] }>("/inventory")
      .then((r) => setTools(r.tools))
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  }, []);

  const skill = SLOTS[slot].skill;
  const all = (tools ?? []).filter((t) => t.skill === skill);
  const paged = usePaged(all, 6, slot);
  const mine = paged.items;
  const held = (s: string) => (tools ?? []).find((t) => t.skill === s && t.equipped);
  const current = mine[Math.min(pick, mine.length - 1)] ?? null;

  // a new slot starts on the tool it holds
  useEffect(() => { setPick(Math.max(0, mine.findIndex((t) => t.equipped))); }, [slot, tools === null, paged.page]);
  useEffect(() => { grid.current?.querySelector(".tool-tile.selected")?.scrollIntoView({ block: "nearest" }); }, [pick, slot]);

  const equip = () => {
    if (!current || current.equipped) return;
    post<{ tools: OwnedTool[] }>("/tools/equip", { instance_id: current.instance_id })
      .then((r) => { setTools(r.tools); setError(null); })
      .catch((e) => setError(e.message));
  };
  const cols = () => (grid.current ? getComputedStyle(grid.current).gridTemplateColumns.split(" ").length : 1);
  const move = (d: number) => setPick((p) => Math.max(0, Math.min(mine.length - 1, p + d)));

  useKeys("Tools", [
    { keys: ["arrowleft"], label: "Move the selection (arrow keys)", run: () => move(-1), repeat: true },
    { keys: ["arrowright"], label: "Move", run: () => move(1), repeat: true, hidden: true },
    { keys: ["arrowup"], label: "Move", run: () => move(-cols()), repeat: true, hidden: true },
    { keys: ["arrowdown"], label: "Move", run: () => move(cols()), repeat: true, hidden: true },
    { keys: ["space"], label: "Equip the selected tool", run: equip },
  ]);

  if (!tools) return null;

  return (
    <div class="tools">
      <PageHead title="Tools" />
      <div class="tool-slots" role="tablist" aria-label="Tool slots">
        {SLOTS.map((s, i) => {
          const t = held(s.skill);
          return (
            <button class={`tool-slot ${i === slot ? "on" : ""}`} role="tab" aria-selected={i === slot} onClick={() => setSlot(i)}>
              <span class="tool-slot-head">{s.label}</span>
              <span class="tool-slot-art">{t ? <ToolArt tool={t} size={64} /> : <Icon art={s.art} size={32} />}</span>
              <span class="tool-slot-parts num">{t ? t.parts : "Empty"}</span>
            </button>
          );
        })}
      </div>

      <div class="tool-pick">
        {mine.length === 0 ? (
          <p class="muted tool-empty">You have no {SLOTS[slot].label.toLowerCase()} yet. Smith one at the forge.</p>
        ) : (
          <div class="tool-grid" ref={grid} role="listbox" aria-label={`Your ${SLOTS[slot].label.toLowerCase()}s`}>
            {mine.map((t, i) => (
              <button class={`tool-tile ${t === current ? "selected" : ""} ${t.equipped ? "held" : ""}`} role="option" aria-selected={t === current}
                onClick={() => setPick(i)} onDblClick={() => { setPick(i); equip(); }} title={`${t.name} ${t.parts}`}>
                <ToolArt tool={t} size={48} />
                <span class="tool-tile-parts num">{t.parts}</span>
              </button>
            ))}
          </div>
        )}
      </div>

      <div class="tool-card card">
        {current ? (
          <>
            <div class="tool-card-art"><ToolArt tool={current} size={96} /></div>
            <div class="tool-card-info">
              <h3 class="tool-card-name">{current.name}</h3>
              <dl class="tool-card-stats">
                <dt>Head</dt><dd class="num">T{current.base}</dd>
                <dt>Handle</dt><dd class="num">T{current.trim}</dd>
                <dt>Quality</dt><dd>{current.quality}</dd>
                <dt>Power</dt><dd class="num">{current.power}</dd>
              </dl>
              {error && <div class="error-text small">{error}</div>}
              {current.equipped ? <div class="tool-card-held">Equipped</div>
                : <button class="primary" onClick={equip}>Equip <Key k="space" /></button>}
            </div>
          </>
        ) : <p class="muted">Pick a slot above.</p>}
      </div>
    </div>
  );
}
