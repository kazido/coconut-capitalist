// What the Battle page and its Phaser board share (see BattleScene.ts). The page owns the plan and the server state; the scene only
// draws them and reports the mouse. Nothing here decides anything: the server owns the rules.
import type { Icon as IconData } from "../../types";

export interface BUnit { id: string; name: string; side: string; x: number; y: number; facing: string; hp: number; max_hp: number; shield: number; alive: boolean; art: string[]; icon: IconData; boss: boolean }
export interface BSkill { id: string; name: string; short: string; description: string; ready: boolean; cooldown: number; pattern: number[][]; move: number; power: number; shape: string; range: number; area: number[][]; through: boolean; chain: number; charged: boolean }
export interface BEvent { t: string; unit?: string; amount?: number; hp?: number; crit?: boolean; x?: number; y?: number; kind?: string; quality?: number; to?: number[]; tiles?: number[][]; skill?: string }
export interface BView {
  board: { w: number; h: number }; outcome: string | null; units: BUnit[]; order: string[]; your_turn: boolean; you: string; move: number;
  reachable: number[][]; skills: BSkill[]; charges: { unit: string; yours: boolean; tiles: number[][] }[]; press: { kind: string } | null;
  events: BEvent[]; summary: { outcome: string; xp: number; kills: number; bits: number; items: { name: string; quantity: number }[]; part: string | null } | null;
}

/** The overlay the page asks the board to draw this frame. */
export interface BTiles {
  reach: number[][]; // walkable tiles: a small dot each
  hover: number[] | null; // the tile under the mouse (its dot grows)
  path: number[][]; // tiles from you to the hovered / locked spot (a dotted line through their centres)
  ghost: number[] | null; // the locked move spot: a ghost of you stands there
  aim: number[][]; // the skill's target tiles
  aimLocked: boolean; // locked (steady) or just a preview (pulsing)
  aimBad: boolean; // the aimed tile is out of range
  range: number[][]; // where a blast may be aimed
  danger: number[][]; // a foe's charged hit
  mine: number[][]; // your own charged skill
}

export interface BBridge {
  view: BView | null;
  tiles: BTiles;
  lowFx: boolean;
  feed: { events: BEvent[]; view: BView }[]; // the page pushes each server answer; the scene plays it, then shows its final state
  onHover: (t: number[] | null) => void;
  onClick: (t: number[]) => void;
  onIdle: (idle: boolean) => void;
}
