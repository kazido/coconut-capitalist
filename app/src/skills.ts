// The skills as the app knows them: name, art, and which page plays them (null = not rebuilt for the app yet; Phase 1 adds them).
import type { Page } from "./router";

export interface SkillInfo {
  id: string;
  name: string;
  art: string[];
  glyph: string;
  page: Page | null;
}

export const SKILLS: Record<string, SkillInfo> = {
  mining: { id: "mining", name: "Mining", art: ["ui_skill_mining"], glyph: "⛏️", page: "mine" },
  fishing: { id: "fishing", name: "Fishing", art: ["ui_skill_fishing"], glyph: "🎣", page: "fishing" },
  foraging: { id: "foraging", name: "Foraging", art: ["ui_skill_foraging"], glyph: "🪓", page: null },
  farming: { id: "farming", name: "Farming", art: ["ui_skill_farming"], glyph: "🌾", page: null },
  combat: { id: "combat", name: "Combat", art: ["ui_skill_combat"], glyph: "⚔️", page: null },
};

export const skillInfo = (id: string): SkillInfo =>
  SKILLS[id] ?? { id, name: id[0].toUpperCase() + id.slice(1), art: [`ui_skill_${id}`], glyph: "✨", page: null };
