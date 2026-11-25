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
  rare: number; // 0 plain, 1 rare, 2 super rare (cococap/ui/flair.py)
  quantity?: number;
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
  strike: { shave: number; window: number; seconds: number };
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
