// The Skills tab of the menu: every skill's level and how far it is to the next one.
import { PageHead, usePaged } from "../Sidebar";
import { skillInfo } from "../skills";
import type { Me } from "../types";
import { Icon } from "../ui/Icon";

export function SkillsPage({ me }: { me: Me | null }) {
  const shown = usePaged((me?.skills ?? []).filter((s) => s.skill !== "combat" /* paused */), 4);
  if (!me) return <div class="page-pad"><div class="card muted">Counting your levels…</div></div>;
  return (
    <div class="page-pad">
      <PageHead title="Skills" />
      <div class="skill-cards">
        {shown.items.map((s) => {
          const info = skillInfo(s.skill);
          return (
            <div class="skill-card card fade-in">
              <Icon art={info.art} icon={{ url: null, text: info.glyph }} size={40} />
              <div class="skill-card-text">
                <h3 class="display">{info.name}</h3>
                <div class="skill-card-level"><span class="num">Level {s.level}</span> <span class="muted small">{s.xp.toLocaleString()} xp</span></div>
                <div class="skill-card-bar"><div style={{ width: `${Math.round(s.progress * 100)}%` }} /></div>
                <div class="muted small">{Math.round(s.progress * 100)}% to level {s.level + 1}</div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
