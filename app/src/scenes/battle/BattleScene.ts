// The battle board in Phaser (docs/plans/tile-combat.md): a flat top-down grid drawn pixel-crisp, units gliding tile to tile at 60fps,
// plan overlays (dots, dotted path, ghost, soft target glow) and the fight's effects: hit stop, white flash, knockback, screen shake,
// per-skill pixel VFX, chunky damage numbers, a crit punch-in, step bounce, wind-up and death puff. Every effect is skipped on Low
// effects (`bridge.lowFx`: units still move, just at once). The page owns the plan and the server answers; this only draws and
// reports the mouse (`bridge.onHover` / `onClick`). Nothing here is gameplay: the server already decided every number it shows.
import type { SceneFactory } from "../PhaserView";
import { artUrl } from "../../ui/Icon";
import { sfx } from "../../sfx";
import type { BBridge, BEvent, BUnit, BView } from "./types";

const C = { grid: 0x3d5a36, gridAlt: 0x44663c, line: 0x34502f, dot: 0x8fd0e8, aim: 0x4a8cc0, aimHi: 0x8fd0e8, danger: 0xc92e34, mine: 0xd98a2f, white: 0xf4e8c8, gold: 0xdcc47c, hpBack: 0x0e1316, hp: 0x60bf5b, hpFoe: 0xc92e34, fire: 0xd98a2f, fireHi: 0xfbd693, frost: 0x8fd0e8, shade: 0x0e1316 };
const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const key = (u: BUnit) => `art_${u.art[0]}`;

interface Sprite { box: Phaser.GameObjects.Container; body: Phaser.GameObjects.Image | Phaser.GameObjects.Text; bar: Phaser.GameObjects.Graphics; hp: number; max: number; foe: boolean; tx: number; ty: number; f: number }

export const battleScene: SceneFactory = (Phaser, rawBridge) => {
  const bridge = rawBridge as unknown as BBridge;
  return class BattleScene extends Phaser.Scene {
    private T = 52;
    private ox = 0;
    private oy = 0;
    private floor?: Phaser.GameObjects.Graphics;
    private over?: Phaser.GameObjects.Graphics;
    private ghost?: Phaser.GameObjects.Image;
    private sprites = new Map<string, Sprite>();
    private playing = false;
    private hover: string | null = null;

    constructor() { super("battle"); }

    preload() {
      for (const u of bridge.view?.units ?? []) {
        const url = artUrl(u.art);
        if (url && !this.textures.exists(key(u))) this.load.image(key(u), url);
      }
    }

    create() {
      this.floor = this.add.graphics();
      this.over = this.add.graphics().setDepth(5);
      this.layout();
      this.scale.on("resize", () => { this.layout(); this.sprites.forEach((s) => this.fit(s)); this.snap(); });
      for (const u of bridge.view?.units ?? []) this.addUnit(u);
      this.snap();
      // the board re-fits whenever its box changes (window resize, the page above it growing): Phaser only watches the window itself
      const host = this.game.canvas.parentElement;
      if (host && typeof ResizeObserver !== "undefined") {
        const ro = new ResizeObserver(() => this.scale.refresh());
        ro.observe(host);
        this.events.once("shutdown", () => ro.disconnect());
        this.game.events.once("destroy", () => ro.disconnect());
      }
      this.input.on("pointermove", (p: Phaser.Input.Pointer) => this.point(p, false));
      this.input.on("pointerdown", (p: Phaser.Input.Pointer) => this.point(p, true));
      this.input.on("gameout", () => { this.hover = null; bridge.onHover(null); });
    }

    // --- layout ----------------------------------------------------------------------------
    private layout() {
      const w = bridge.view?.board.w ?? 10, h = bridge.view?.board.h ?? 5;
      this.T = Math.max(16, Math.floor(Math.min(this.scale.width / w, this.scale.height / h)));
      this.ox = Math.floor((this.scale.width - this.T * w) / 2);
      this.oy = Math.floor((this.scale.height - this.T * h) / 2);
      const g = this.floor!.clear();
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        g.fillStyle((x + y) % 2 ? C.gridAlt : C.grid, 1).fillRect(this.ox + x * this.T, this.oy + y * this.T, this.T, this.T);
        g.lineStyle(1, C.line, 1).strokeRect(this.ox + x * this.T + 0.5, this.oy + y * this.T + 0.5, this.T - 1, this.T - 1);
      }
    }
    private cx = (x: number) => this.ox + x * this.T + this.T / 2;
    private cy = (y: number) => this.oy + y * this.T + this.T / 2;

    private point(p: Phaser.Input.Pointer, click: boolean) {
      const w = bridge.view?.board.w ?? 10, h = bridge.view?.board.h ?? 5;
      const x = Math.floor((p.x - this.ox) / this.T), y = Math.floor((p.y - this.oy) / this.T);
      const inside = x >= 0 && y >= 0 && x < w && y < h;
      const id = inside ? `${x},${y}` : null;
      if (id !== this.hover) { this.hover = id; bridge.onHover(inside ? [x, y] : null); }
      if (click && inside) bridge.onClick([x, y]);
    }

    // --- units -----------------------------------------------------------------------------
    private addUnit(u: BUnit) {
      const url = artUrl(u.art);
      let body: Sprite["body"];
      if (url) {
        body = this.add.image(0, 0, key(u));
      } else body = this.add.text(0, 0, u.icon.text ?? "?", { fontSize: "32px" }).setOrigin(0.5);
      if (u.side === "enemy" && body instanceof Phaser.GameObjects.Image) body.setFlipX(true); // the art looks right, foes come from the right
      const bar = this.add.graphics();
      const box = this.add.container(0, 0, [body, bar]).setDepth(10);
      this.sprites.set(u.id, { box, body, bar, hp: u.hp, max: u.max_hp, foe: u.side === "enemy", tx: u.x, ty: u.y, f: u.boss ? 1.1 : 0.95 });
      this.fit(this.sprites.get(u.id)!);
    }

    /** Size a unit to its tile: whole-number zoom for pixel art whenever the tile is bigger than the art. */
    private fit(s: Sprite) {
      const size = this.T * s.f, b = s.body;
      const k = size / Math.max(b.width, b.height);
      b.setScale(b instanceof Phaser.GameObjects.Image ? (k >= 0.75 ? Math.max(1, Math.round(k)) : k) : k);
    }

    private drawBar(s: Sprite) {
      const w = this.T * 0.72, h = 4;
      s.bar.clear().fillStyle(C.hpBack, 1).fillRect(-w / 2, this.T * 0.36, w, h)
        .fillStyle(s.foe ? C.hpFoe : C.hp, 1).fillRect(-w / 2, this.T * 0.36, Math.round((w * Math.max(0, s.hp)) / s.max), h);
    }

    /** Put every unit exactly where the latest server state says (after a playback, a resize or at the start). */
    private snap(v: BView | null = bridge.view) {
      if (!v) return;
      for (const u of v.units) {
        const s = this.sprites.get(u.id);
        if (!s) continue;
        s.tx = u.x; s.ty = u.y; s.hp = u.hp; s.max = u.max_hp;
        s.box.setPosition(this.cx(u.x), this.cy(u.y)).setVisible(u.alive).setScale(1).setAlpha(1);
        s.body.setPosition(0, 0);
        this.clearFlash(s);
        this.drawBar(s);
      }
    }

    // --- every frame: the plan overlay, then the next answer to play -----------------------------------------------------
    update(time: number) {
      const t = bridge.tiles, g = this.over!.clear(), T = this.T;
      const pulse = bridge.lowFx ? 1 : Math.floor(time / 500) % 2 ? 0.6 : 1; // a gentle 2-step pulse
      const glow = (list: number[][], colour: number, alpha: number) => {
        for (const [x, y] of list) { // a soft wash in the cell's centre: three stacked, fainter-edged layers, no outline
          const px = this.ox + x * T, py = this.oy + y * T;
          for (const [inset, a] of [[0.14, 0.1], [0.24, 0.12], [0.34, 0.16]]) {
            const m = Math.round(T * inset);
            g.fillStyle(colour, Math.min(1, alpha * a * pulse * 2)).fillRect(px + m, py + m, T - 2 * m, T - 2 * m);
          }
        }
      };
      glow(t.range, C.dot, 0.35);
      glow(t.mine, C.mine, 1);
      glow(t.danger, C.danger, 1);
      glow(t.aim, t.aimBad ? 0xbdab8f : t.aimLocked ? C.aimHi : C.aim, t.aimLocked ? 1.2 : 0.9);
      if (!this.playing) {
        for (const [x, y] of t.reach) { // every tile you can walk to: a small faint fill in the cell's centre (a touch brighter under the mouse)
          const hov = !!t.hover && t.hover[0] === x && t.hover[1] === y, m = Math.round(T * (hov ? 0.22 : 0.3));
          g.fillStyle(C.dot, hov ? 0.3 : 0.13).fillRect(this.ox + x * T + m, this.oy + y * T + m, T - 2 * m, T - 2 * m);
        }
        const pts = t.path, dd = Math.max(3, Math.round(T / 16));
        const layers: [number, number][] = bridge.lowFx ? [[dd, 0.9]] : [[dd * 3, 0.1], [dd * 2, 0.18], [dd, 0.95]]; // a soft pixel glow around a bright core
        for (let i = 1; i < pts.length; i++) { // follows the real path, tile centre to tile centre
          const ax = this.cx(pts[i - 1][0]), ay = this.cy(pts[i - 1][1]), bx = this.cx(pts[i][0]), by = this.cy(pts[i][1]);
          const n = Math.max(1, Math.round(T / dd));
          for (let k = 0; k <= n; k++) {
            const px = Math.round(ax + ((bx - ax) * k) / n), py = Math.round(ay + ((by - ay) * k) / n);
            for (const [size, alpha] of layers) g.fillStyle(C.white, alpha).fillRect(px - Math.floor(size / 2), py - Math.floor(size / 2), size, size);
          }
        }
        if (pts.length) { const e = pts[pts.length - 1]; g.fillStyle(C.white, 1).fillRect(Math.round(this.cx(e[0]) - dd), Math.round(this.cy(e[1]) - dd), dd * 2, dd * 2); }
      }
      this.drawGhost();
      if (!this.playing && !bridge.feed.length && bridge.view) { // at rest, every bar shows exactly what the server says
        for (const u of bridge.view.units) {
          const s = this.sprites.get(u.id);
          if (s && (s.hp !== u.hp || s.max !== u.max_hp)) { s.hp = u.hp; s.max = u.max_hp; this.drawBar(s); }
        }
      }
      if (!this.playing && bridge.feed.length) {
        const item = bridge.feed.shift()!;
        this.playing = true;
        bridge.onIdle(false);
        this.play(item.events, item.view).catch(() => {}).finally(() => { this.snap(item.view); this.playing = false; if (!bridge.feed.length) bridge.onIdle(true); });
      }
    }

    private drawGhost() {
      const t = bridge.tiles.ghost, me = bridge.view?.units.find((u) => u.id === bridge.view?.you);
      const src = me && this.sprites.get(me.id)?.body;
      if (!t || !src || !(src instanceof Phaser.GameObjects.Image) || this.playing) { this.ghost?.setVisible(false); return; }
      if (!this.ghost) this.ghost = this.add.image(0, 0, src.texture.key).setDepth(6).setAlpha(0.5);
      this.ghost.setTexture(src.texture.key).setScale(src.scaleX).setPosition(this.cx(t[0]), this.cy(t[1])).setVisible(true);
    }

    // --- playback --------------------------------------------------------------------------------------------------------
    private get fx() { return !bridge.lowFx; }
    private tween(targets: object, props: object, ms: number, ease = "Linear"): Promise<void> {
      if (!this.fx && ms > 0) ms = Math.min(ms, 60);
      return new Promise((res) => this.tweens.add({ targets, ...props, duration: ms, ease, onComplete: () => res() }));
    }

    private async play(events: BEvent[], view: BView) {
      const units = new Map(view.units.map((u) => [u.id, u]));
      for (let i = 0; i < events.length; i++) {
        const e = events[i], s = e.unit ? this.sprites.get(e.unit) : undefined;
        if (e.t === "move" && s && e.to) await this.glide(s, e.to);
        else if (e.t === "skill" && s && this.fx) await this.windUp(s, events, i);
        else if (e.t === "swing" && e.tiles && e.unit) {
          const victims: string[] = [];
          for (let j = i + 1; j < events.length && events[j].t === "hit"; j++) victims.push(events[j].unit!);
          if (this.fx) await this.vfx(e, victims);
        } else if (e.t === "hit" && s) await this.hit(s, e, events, units.get(e.unit!));
        else if (e.t === "down" && s) await this.die(s);
        else if (e.t === "press") sfx(e.quality! >= 0.85 ? "perfect" : e.quality! > 0 ? "good" : "missed");
      }
    }

    private async glide(s: Sprite, to: number[]) {
      const steps = Math.abs(to[0] - s.tx) + Math.abs(to[1] - s.ty);
      s.tx = to[0]; s.ty = to[1];
      if (!this.fx) { s.box.setPosition(this.cx(to[0]), this.cy(to[1])); return; }
      const ms = 130 * Math.max(1, steps);
      const hop = this.tween(s.body, { y: -6, yoyo: true, repeat: Math.max(1, steps) - 1 }, 65, "Sine.easeOut"); // a bounce per tile
      await Promise.all([this.tween(s.box, { x: this.cx(to[0]), y: this.cy(to[1]) }, ms, "Sine.easeInOut"), hop]);
      s.body.y = 0;
    }

    private async windUp(s: Sprite, events: BEvent[], i: number) {
      const swing = events.slice(i).find((x) => x.t === "swing");
      const c = swing?.tiles?.length ? swing.tiles[0] : [s.tx, s.ty];
      const dx = Math.sign(c[0] - s.tx) || 0, dy = Math.sign(c[1] - s.ty) || 0;
      await this.tween(s.body, { x: -dx * 5, y: -dy * 5 }, 80, "Sine.easeOut");
      await this.tween(s.body, { x: dx * 8, y: dy * 8 }, 50, "Quad.easeIn");
      this.tween(s.body, { x: 0, y: 0 }, 90);
    }

    private async hit(s: Sprite, e: BEvent, events: BEvent[], u?: BUnit) {
      const amount = e.amount ?? 0, crit = !!e.crit;
      s.hp = e.hp ?? Math.max(0, s.hp - amount); // the server says what is left
      this.drawBar(s);
      sfx(crit ? "perfect" : "chop");
      const px = s.box.x, py = s.box.y;
      if (this.fx) {
        const from = events.find((x) => x.t === "swing" && x.unit !== e.unit);
        const a = from?.unit ? this.sprites.get(from.unit) : undefined;
        const dx = a ? Math.sign(s.tx - a.tx) : 1, dy = a ? Math.sign(s.ty - a.ty) : 0;
        this.setFlash(s);
        this.cameras.main.shake(110, Math.min(0.03, 0.004 + (amount / Math.max(1, s.max)) * 0.05));
        if (crit) this.crit();
        await wait(60); // hit stop
        const nudge = this.tween(s.box, { x: px + (dx || (s.foe ? 1 : -1)) * 7, y: py + dy * 7 }, 50, "Quad.easeOut").then(() => this.tween(s.box, { x: px, y: py }, 90, "Quad.easeIn"));
        this.clearFlashSoon(s);
        this.number(px, py, amount, crit, s.foe);
        await nudge;
      } else this.number(px, py, amount, crit, s.foe);
      void u;
    }

    private setFlash(s: Sprite) { if (s.body instanceof Phaser.GameObjects.Image) s.body.setTint(0xffffff).setTintMode(Phaser.TintModes.FILL); else s.body.setAlpha(0.3); }
    private clearFlash(s: Sprite) { if (s.body instanceof Phaser.GameObjects.Image) s.body.clearTint().setTintMode(Phaser.TintModes.MULTIPLY); else s.body.setAlpha(1); }
    private clearFlashSoon(s: Sprite) { setTimeout(() => this.clearFlash(s), 90); }

    private number(x: number, y: number, amount: number, crit: boolean, foe: boolean) {
      const txt = this.add.text(x, y - this.T * 0.3, String(amount), {
        fontFamily: "Monogram, monospace", fontSize: crit ? "40px" : "32px", color: crit ? "#dcc47c" : foe ? "#f4e8c8" : "#c92e34", stroke: "#0e1316", strokeThickness: 5,
      }).setOrigin(0.5).setDepth(30);
      if (!this.fx) { setTimeout(() => txt.destroy(), 700); return; }
      txt.setScale(0.4);
      this.tweens.add({ targets: txt, scale: crit ? 1.4 : 1.15, duration: 90, ease: "Back.easeOut" });
      this.tweens.add({ targets: txt, y: y - this.T * 0.9, duration: 220, ease: "Quad.easeOut", onComplete: () => // pops up, then falls
        this.tweens.add({ targets: txt, y: y - this.T * 0.1, alpha: 0, duration: 420, ease: "Quad.easeIn", onComplete: () => txt.destroy() }) });
    }

    private crit() {
      const big = this.add.text(this.scale.width / 2, this.oy + this.T * 0.6, "CRIT!", { fontFamily: "Monogram, monospace", fontSize: "64px", color: "#dcc47c", stroke: "#0e1316", strokeThickness: 8 }).setOrigin(0.5).setDepth(40).setScale(0.3);
      this.tweens.add({ targets: big, scale: 1, duration: 120, ease: "Back.easeOut" });
      this.tweens.add({ targets: big, alpha: 0, y: big.y - 16, delay: 450, duration: 250, onComplete: () => big.destroy() });
      const cam = this.cameras.main;
      cam.setZoom(1.12);
      this.tweens.add({ targets: cam, zoom: 1, duration: 260, ease: "Quad.easeOut" }); // the camera punches in, then settles
    }

    private async die(s: Sprite) {
      sfx("miss");
      if (this.fx) {
        this.puff(s.box.x, s.box.y, 0xbdab8f, 10);
        await this.tween(s.box, { scale: 0.1, alpha: 0 }, 220, "Quad.easeIn");
      }
      s.box.setVisible(false);
    }

    // --- pixel bits: every effect is a handful of square chips ------------------------------------------------------------------
    private chip(x: number, y: number, size: number, colour: number, alpha = 1) {
      return this.add.rectangle(Math.round(x), Math.round(y), size, size, colour, alpha).setDepth(20);
    }
    /** Chips flying out from a point in 3 or 4 steps and fading. */
    private puff(x: number, y: number, colour: number, n: number, speed = 30, rise = 0) {
      for (let i = 0; i < n; i++) {
        const a = (i / n) * Math.PI * 2 + Math.random(), r = speed * (0.5 + Math.random());
        const c = this.chip(x, y, 4 + Math.floor(Math.random() * 3), colour);
        this.tweens.add({ targets: c, x: x + Math.cos(a) * r, y: y + Math.sin(a) * r - rise, alpha: 0, duration: 380, ease: "Quad.easeOut", onComplete: () => c.destroy() });
      }
    }
    private centre(tiles: number[][]): [number, number] {
      const n = tiles.length || 1;
      return [tiles.reduce((a, t) => a + this.cx(t[0]), 0) / n, tiles.reduce((a, t) => a + this.cy(t[1]), 0) / n];
    }
    private flashTiles(tiles: number[][], colour: number, alpha = 0.7) {
      for (const [x, y] of tiles) {
        const r = this.add.rectangle(this.cx(x), this.cy(y), this.T - 4, this.T - 4, colour, alpha).setDepth(19);
        this.tweens.add({ targets: r, alpha: 0, duration: 260, ease: "Steps", onComplete: () => r.destroy() });
      }
    }
    /** A fast square head racing from a to b, shedding fading trail chips. */
    private async bolt(a: number[], b: number[], colour: number, size = 6, ms = 160) {
      const head = this.chip(a[0], a[1], size, colour);
      let last = 0;
      await new Promise<void>((res) => this.tweens.add({ targets: head, x: b[0], y: b[1], duration: ms, ease: "Quad.easeIn", onComplete: () => res(),
        onUpdate: (tw: Phaser.Tweens.Tween) => { const p = tw.progress; if (p - last > 0.08) { last = p; const c = this.chip(head.x, head.y, size - 2, colour, 0.8); this.tweens.add({ targets: c, alpha: 0, duration: 180, onComplete: () => c.destroy() }); } } }));
      head.destroy();
    }

    private async vfx(e: BEvent, victims: string[]) {
      const user = this.sprites.get(e.unit!)!, from = [user.box.x, user.box.y], tiles = e.tiles!, id = e.skill ?? "";
      const [mx, my] = this.centre(tiles);
      if (["fireball"].includes(id)) {
        await this.bolt(from, [mx, my], C.fire, 8, 200);
        this.flashTiles(tiles, C.fire);
        this.puff(mx, my, C.fireHi, 8, 36, 24); this.puff(mx, my, C.fire, 10, 30, 30);
        await wait(120);
      } else if (id === "frost_bolt" || id === "blizzard") {
        if (id === "frost_bolt") await this.bolt(from, [mx, my], C.frost, 6, 150);
        this.flashTiles(tiles, C.frost, 0.55);
        for (const t of id === "blizzard" ? tiles : tiles.slice(-1)) { this.puff(this.cx(t[0]), this.cy(t[1]), C.frost, 6, 22); this.puff(this.cx(t[0]), this.cy(t[1]), C.white, 3, 14); }
        await wait(140);
      } else if (id === "chain_lightning") {
        const pts = [from, ...victims.map((v) => { const s = this.sprites.get(v)!; return [s.box.x, s.box.y]; })];
        for (let f = 0; f < 3; f++) {
          const g = this.add.graphics().setDepth(22);
          g.lineStyle(f % 2 ? 2 : 4, f % 2 ? C.white : C.frost, 1);
          for (let k = 1; k < pts.length; k++) { // a jagged line from one foe to the next
            const [ax, ay] = pts[k - 1], [bx, by] = pts[k];
            g.beginPath().moveTo(ax, ay);
            for (let s = 1; s < 5; s++) g.lineTo(ax + ((bx - ax) * s) / 5 + (Math.random() - 0.5) * 18, ay + ((by - ay) * s) / 5 + (Math.random() - 0.5) * 18);
            g.lineTo(bx, by).strokePath();
          }
          await wait(55);
          g.destroy();
        }
      } else if (id === "meteor") {
        const rock = this.chip(mx + this.T * 3, my - this.T * 4, 14, C.fire);
        let last = 0;
        await new Promise<void>((res) => this.tweens.add({ targets: rock, x: mx, y: my, duration: 320, ease: "Quad.easeIn", onComplete: () => res(),
          onUpdate: (tw: Phaser.Tweens.Tween) => { if (tw.progress - last > 0.06) { last = tw.progress; const c = this.chip(rock.x, rock.y, 10, C.fireHi, 0.9); this.tweens.add({ targets: c, alpha: 0, scale: 0.3, duration: 220, onComplete: () => c.destroy() }); } } }));
        rock.destroy();
        this.cameras.main.shake(220, 0.018);
        this.flashTiles(tiles, C.fireHi, 0.8);
        this.puff(mx, my, C.fire, 18, 60, 30); this.puff(mx, my, C.fireHi, 10, 40, 40); this.puff(mx, my, C.shade, 8, 70);
        await wait(150);
      } else if (id === "volley") {
        for (const t of tiles) {
          const x = this.cx(t[0]), y = this.cy(t[1]);
          const arrow = this.add.rectangle(x, y - this.T * 3, 2, 12, C.white).setDepth(20);
          this.tweens.add({ targets: arrow, y, duration: 170, delay: Math.random() * 90, ease: "Quad.easeIn", onComplete: () => { arrow.destroy(); this.puff(x, y, C.white, 3, 10); } });
        }
        await wait(260);
      } else if (e.skill && ["quick_shot", "power_shot", "rapid_bolt", "pinning_shot", "barbed_arrow", "sniper_shot"].includes(id) || (tiles.length > 1 && this.isLine(from, tiles))) {
        const end = tiles[tiles.length - 1];
        await this.bolt(from, [this.cx(end[0]), this.cy(end[1])], C.white, 5, 140);
        this.puff(this.cx(end[0]), this.cy(end[1]), C.white, 4, 14);
      } else if (tiles.length) { // a melee swing: a white arc of chips swept across the struck tiles
        const a = Math.atan2(my - from[1], mx - from[0]);
        const r = this.T * (tiles.length > 3 ? 0.9 : 0.55);
        const [ax, ay] = tiles.length > 3 ? [from[0], from[1]] : [mx, my];
        const sweep = tiles.length > 1 ? 1.1 : 0.8;
        for (let i = 0; i < 8; i++) {
          const ang = (tiles.length > 3 ? (i / 8) * Math.PI * 2 : a - sweep + (i / 7) * sweep * 2);
          const c = this.chip(ax + Math.cos(ang) * r, ay + Math.sin(ang) * r, 6, i > 5 ? C.white : C.gold, 0);
          this.tweens.add({ targets: c, alpha: { from: 1, to: 0 }, delay: i * 16, duration: 170, ease: "Steps", onComplete: () => c.destroy() });
        }
        this.flashTiles(tiles, C.white, 0.3);
        await wait(150);
      }
    }
    private isLine(from: number[], tiles: number[][]) {
      return tiles.every((t) => Math.abs(this.cx(t[0]) - from[0]) < 2 || Math.abs(this.cy(t[1]) - from[1]) < 2);
    }
  };
};
