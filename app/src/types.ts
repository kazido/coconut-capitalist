// The JSON the server sends (cococap/api/views.py). Keep in step with it.

export interface Icon {
  url: string | null;
  text: string | null;
}

export interface Item {
  id: string;
  name: string;
  rarity: number;
  category: string;
  icon: Icon;
  art: string[]; // bundled art names, best first (app/public/art); `icon` is the fallback
  rare: number; // 0 plain, 1 rare, 2 super rare (cococap/ui/flair.py)
  stars: number; // quality 0-3
  skill: string | null;
  value: number; // base sell price (0 = can't be sold)
  quantity?: number;
}

export interface InfoLine {
  kind: string; // "mining", "fishing", "foraging", "farming", "combat", "shop", "craft", "quest", "ship", "upgrade", "other"
  text: string;
}

export interface ItemDetail {
  item: Item;
  description: string;
  wiki: string;
  rarity_name: string;
  sell_price: number;
  sell_bonuses: InfoLine[];
  sources: InfoLine[];
  uses: InfoLine[];
  quest: boolean;
  sellable: boolean;
  sell_here: number; // one, here, with the area bonus and haggling
  shop_problem: string | null;
}

export interface Skill {
  skill: string;
  level: number;
  xp: number;
  progress: number;
}

export interface Me {
  username: string;
  name: string;
  bits: number;
  tokens: number;
  luckbucks: number;
  skills: Skill[];
  area: Area;
  dev: boolean; // logged in as the dev account on a dev server: the Dev page is on
}

export interface Area {
  id: string;
  name: string;
  icon: Icon;
  art: string[];
  description: string;
  skills: string[];
}

export interface Site {
  id: string;
  name: string;
  icon: Icon;
}

export type Feel = "soft" | "firm" | "hard" | "rich" | "hole";

export interface AheadCell {
  feel: Feel;
  best?: boolean;
  vent?: boolean;
  item?: Item;
}

export interface DugCell {
  sign: string;
  dug: boolean;
  item?: Item;
}

export interface Run {
  site: { id: string; name: string };
  mine_type: { id: string; name: string; description: string };
  depth: number;
  floor: number;
  columns: number;
  cursors: number[];
  pressure: number;
  risk: number;
  warning: { name: string; emoji: string };
  braces: number;
  bombs: number;
  magnet: boolean;
  ping: boolean;
  second_wind: boolean;
  milestones: number[];
  ahead: { depth: number; cells: AheadCell[] }[];
  dug: { depth: number; cells: DugCell[] }[];
  haul: Item[];
  finished: boolean;
  outcome: "left" | "collapse" | "wyrmhole" | "floor" | null;
  strike: { shave: number; window: number; seconds: number; chain_window: number; chain_cap: number };
}

export interface MineEvent {
  kind: "dig" | "bomb" | "brace" | "ping" | "leave";
  strike?: number;
  found?: Item[];
  collapsed?: boolean;
  wyrmhole?: boolean;
  lost?: Item[];
  vented?: number;
  caches?: number;
  vault?: Item[];
  milestone?: number | null;
  second_wind?: boolean;
  lifeline?: boolean;
  chain?: number;
  crit?: boolean;
}

export interface Summary {
  outcome: string;
  haul: Item[];
  xp: number;
  lodes: number;
  depth: number;
  notes: string[];
}

export interface MineState {
  run: Run | null;
  event: MineEvent | null;
  summary: Summary | null;
}

export type LiveEvent =
  | { type: "chat"; name: string; text: string; at: number }
  | { type: "drop"; name: string; item: Item; level: number; at: number }
  | { type: "presence"; online: string[] }
  | { type: "history"; events: LiveEvent[] };

// ---- fishing (cococap/api/fishing.py) ----
export interface FishAt extends Item {
  distance: number; // 0 (commonest, nearest) .. 1 (rarest, farthest)
}

export interface Water {
  id: string;
  name: string;
  icon: Icon;
  description: string;
  fish: FishAt[];
}

export interface FishQuest {
  text: string;
  kind: string; // daily | weekly
  progress: number;
  count: number;
  done: boolean;
  fish: Item;
}

export interface FishingWaters {
  waters: Water[];
  reach: number; // a throw of power p reaches fish with distance <= p + reach
  quests: FishQuest[];
  radar: { level: number; on: boolean; batteries: number } | null;
  hint: string | null;
}

export type FishRun = "left" | "right" | "tired" | "hidden";

export interface Fight {
  kind: string; // darter | sulker | runner
  rise: number;
  fall: number;
  run_pull: number;
  run_back: number;
  runs: FishRun[];
  slack: number;
  reel_seconds: number;
  run_seconds: number;
  min_seconds: number;
}

export interface FishLine {
  power: number;
  bite_in: number;
  window: number;
  hooked: boolean;
  done: boolean;
  quick: boolean;
  water: string | null;
  fish: Item | null;
  fight: Fight | null;
}

export interface FishCatch {
  fish: Item;
  size: number;
  xp: number;
  haul: Item[];
  bits: number;
  notes: string[];
  hallucination: string | null;
}

export interface Landed {
  caught: boolean;
  reason: string;
  reveals: { before: string; was: string }[];
  quick_seconds: number | null;
  catch: FishCatch | null;
}
