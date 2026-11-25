// The detail card for one item: big art, tier, what it is, what it sells for, where it comes from and what it is used in.
// Everything comes from GET /items/{id} (cococap/services/item_info.py), so new content shows up without client changes.
import { useEffect, useRef, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import type { InfoLine, ItemDetail } from "../types";
import { Icon, ItemIcon, Stars } from "../ui/Icon";
import { Key, KeyButton, useKeys } from "../ui/keys";
import { floatUp, glowPulse, popIn } from "../ui/motion";

const KIND_ICON: Record<string, string> = {
  mining: "ui_skill_mining", fishing: "ui_skill_fishing", foraging: "ui_skill_foraging", farming: "ui_skill_farming",
  combat: "ui_skill_combat", shop: "ui_shop", craft: "ui_craft", quest: "ui_quest", ship: "ui_ship", upgrade: "ui_upgrade", other: "ui_sparkle",
};

export function ItemCard({ id, toolArt, selling, onSelling, onSold, onLoggedOut }: {
  id: string; toolArt?: string; selling: boolean; onSelling: (v: boolean) => void; onSold: (left: number) => void; onLoggedOut: () => void;
}) {
  const [detail, setDetail] = useState<ItemDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const card = useRef<HTMLElement>(null);
  const art = useRef<HTMLDivElement>(null);

  useEffect(() => {
    get<ItemDetail>(`/items/${encodeURIComponent(id)}`)
      .then((d) => { setDetail(d); popIn(art.current); })
      .catch((e) => (e instanceof LoggedOut ? onLoggedOut() : setError(e.message)));
  }, [id]);
  useEffect(() => (detail && detail.item.rarity >= 5 ? glowPulse(art.current) : undefined), [detail]);

  if (error) return <aside class="item-card card error-text">{error}</aside>;
  if (!detail) return null; // (the first time only: after that the last item shows until the next loads)
  const { item } = detail;

  return (
    <aside class={`item-card card tier-${item.rarity}`} ref={card}>
      <div class="item-card-top">
        <div class={`card-art ${item.rarity >= 5 ? "glow" : ""}`} ref={art}>
          {toolArt ? <img class="art" src={toolArt} width={64} height={64} alt={item.name} draggable={false} /> : <ItemIcon item={item} size={64} bare />}
          {item.stars ? <span class="card-art-stars"><Stars n={item.stars} size={16} /></span> : null}
        </div>
        <div class="card-title">
          <h2 class="display">{item.name}</h2>
          <div class="row">
            <span class="tier-badge">T{item.rarity}</span>
            <span class="pill">{item.category.replace("_", " ")}</span>
          </div>
          <div class="owned">You have <b class="num">{(item.quantity ?? 0).toLocaleString()}</b>{item.stars ? <Stars n={item.stars} size={16} /> : null}</div>
        </div>
      </div>
      {detail.description && <p class="card-desc">{detail.description}</p>}

      <div class="card-sell">
        {detail.sellable ? (
          <>
            <div class="price"><b class="num">{detail.sell_here.toLocaleString()}</b> bits each
              {detail.sell_here !== detail.sell_price && <span class="muted small"> (base {detail.sell_price.toLocaleString()})</span>}</div>
            {!detail.shop_problem && (item.quantity ?? 0) > 0 && <KeyButton k="s" class="small" onClick={() => onSelling(true)}>Sell…</KeyButton>}
          </>
        ) : <p class="muted small">{detail.quest ? "A quest item: it can't be sold." : "This can't be sold."}</p>}
      </div>
      {detail.sellable && detail.shop_problem && <p class="muted small">{detail.shop_problem}</p>}
      {detail.sell_bonuses.length > 0 && <Section title="Price bonuses">{detail.sell_bonuses.map((l) => <Line line={l} />)}</Section>}
      {detail.wiki && detail.wiki !== detail.description && <Section title="About">{<p class="card-wiki muted">{detail.wiki}</p>}</Section>}
      <Section title="Where it comes from">{detail.sources.length ? detail.sources.map((l) => <Line line={l} />) : <p class="muted small">Nowhere yet.</p>}</Section>
      <Section title="What it's used for">{detail.uses.length ? detail.uses.map((l) => <Line line={l} />) : <p class="muted small">Nothing yet: sell it, or keep it as a trophy.</p>}</Section>

      {selling && detail.sellable && !detail.shop_problem && (
        <SellConfirm detail={detail} onClose={() => onSelling(false)} onSold={(left, earned) => {
          onSelling(false);
          floatUp(`+${earned.toLocaleString()} bits`, card.current!, { color: "var(--accent)", big: true });
          setDetail({ ...detail, item: { ...item, quantity: left } });
          onSold(left);
        }} />
      )}
    </aside>
  );
}

/** An expandable block of the card (the first stays open; the rest fold away to keep the card short). */
function Section({ title, open, children }: { title: string; open?: boolean; children: preact.ComponentChildren }) {
  return <details class="card-section" open={open}><summary>{title}</summary><div class="card-section-body">{children}</div></details>;
}

function Line({ line }: { line: InfoLine }) {
  return <div class="info-line"><span class="info-kind" title={line.kind}><Icon art={[KIND_ICON[line.kind] ?? "ui_sparkle"]} size={20} /></span><span>{line.text}</span></div>;
}

/** "Sell how many?": 1, half, all, or a number. Enter sells, Esc cancels. */
function SellConfirm({ detail, onClose, onSold }: { detail: ItemDetail; onClose: () => void; onSold: (left: number, earned: number) => void }) {
  const owned = detail.item.quantity ?? 0;
  const [amount, setAmount] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const sell = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const r = await post<{ earned: number; left: number }>(`/items/${encodeURIComponent(detail.item.id)}/sell`, { quantity: amount });
      onSold(r.left, r.earned);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };
  useKeys("Sell", [
    { keys: ["enter"], label: "Sell", run: sell, inInputs: true },
    { keys: ["escape"], label: "Cancel", run: onClose, inInputs: true },
  ], { modal: true });
  const options = [...new Set([1, Math.floor(owned / 2), owned])].filter((n) => n >= 1);
  return (
    <div class="overlay" onClick={onClose}>
      <div class="card sell-box pop" onClick={(e) => e.stopPropagation()}>
        <h2 class="display">Sell {detail.item.name}?</h2>
        <div class="row">
          {options.map((n) => <button class={amount === n ? "active-choice" : ""} onClick={() => setAmount(n)}>{n === owned ? `All (${n})` : n}</button>)}
          <input type="number" min={1} max={owned} value={amount} style={{ width: "90px" }}
            onInput={(e) => setAmount(Math.max(1, Math.min(owned, Number(e.currentTarget.value) || 1)))} />
        </div>
        <p class="price">You get <b class="num">{(detail.sell_here * amount).toLocaleString()}</b> bits.</p>
        {error && <p class="error-text">{error}</p>}
        <div class="row">
          <button class="primary" onClick={sell} disabled={busy}>Sell <Key k="enter" /></button>
          <button class="ghost" onClick={onClose}>Cancel <Key k="escape" /></button>
        </div>
      </div>
    </div>
  );
}
