// The fishing scene's picture: sky, a jetty with the angler, the water (a small shimmer shader), the rod, the line and the bobber, the
// fish's shadow in a fight, and splashes. It only DRAWS: the page runs the game and writes plain numbers into `bridge` every frame.
// Everything the player must read (the power meter, the bite, the tension bar, which way a run goes) is also on the page in the DOM,
// so with Low effects (no Phaser at all) nothing gameplay-critical is lost.
//
// bridge: phase (0 idle, 1 charging, 2 waiting, 3 bite, 4 fight, 5 over), power (0..1, the meter or the throw), reeled (0..1),
// tension (0..1), run (-1 left, 1 right, 2 hidden, 3 tired, 0 none), splash / snap / caught (counters: a change plays the effect).
import type { SceneFactory } from "../PhaserView";

export const PHASE = { idle: 0, charging: 1, waiting: 2, bite: 3, fight: 4, over: 5 } as const;

const WATER = `
#pragma phaserTemplate(shaderName)
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 outTexCoord;
uniform float uTime;
uniform vec2 uResolution;
uniform float uBobber;   // 0..1 across the water, where the bobber is (the shimmer gathers under it)

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}

void main() {
  vec2 uv = vec2(outTexCoord.x, 1.0 - outTexCoord.y);   // y down: 0 is the waterline
  vec2 px = floor(uv * uResolution / 3.0) * 3.0;          // chunky, to sit with the pixel art
  vec3 shallow = vec3(0.16, 0.42, 0.52), deep = vec3(0.04, 0.12, 0.22);
  vec3 col = mix(shallow, deep, smoothstep(0.0, 1.0, uv.y));
  // Glints: thin bright streaks drifting along the surface, denser near the top and under the bobber.
  float n = noise(vec2(px.x / 26.0 + uTime * 0.6, px.y / 5.0 - uTime * 0.25));
  float streak = smoothstep(0.78, 0.95, n) * (1.0 - uv.y) * 0.55;
  float near = exp(-pow((uv.x - uBobber) * 5.0, 2.0)) * exp(-uv.y * 6.0);
  col += vec3(0.75, 0.9, 1.0) * (streak + near * 0.35 * (0.6 + 0.4 * sin(uTime * 3.0 + px.x * 0.05)));
  gl_FragColor = vec4(col, 1.0);
}
`;

const SKY_TOP = 0x1d2b48, SKY_LOW = 0xe9a467;
const WOOD = 0x6b4a2b, WOOD_DARK = 0x3e2a17, LINE = 0xf4efe2, BOBBER = 0xe2574c;

function lerpColor(a: number, b: number, t: number): number {
  const ch = (c: number, s: number) => (c >> s) & 255;
  const mix = (s: number) => Math.round(ch(a, s) + (ch(b, s) - ch(a, s)) * t) << s;
  return mix(16) | mix(8) | mix(0);
}

export const fishingScene: SceneFactory = (Phaser, bridge) =>
  class FishingScene extends Phaser.Scene {
    private sky?: Phaser.GameObjects.Graphics;
    private g?: Phaser.GameObjects.Graphics;
    private water?: Phaser.GameObjects.Shader;
    private spray?: Phaser.GameObjects.Particles.ParticleEmitter;
    private seen = { splash: 0, snap: 0, caught: 0 };
    private bobberX = 0;
    private bobberY = 0;
    private shadow = 0; // the fish's shadow, -1..1 left/right of the bobber
    private jolt = 0; // the rod shakes a moment after a snap or a strain

    constructor() {
      super("fishing");
    }

    private layout() {
      const { width: w, height: h } = this.scale;
      const waterline = Math.round(h * 0.56);
      const jetty = Math.round(Math.max(120, w * 0.18));
      return { w, h, waterline, jetty, near: jetty + 40, far: w - 70 };
    }

    create() {
      const L = this.layout();
      this.sky = this.add.graphics();
      this.water = this.add.shader({
        name: "fishing-water",
        fragmentSource: WATER,
        setupUniforms: (setUniform: (name: string, value: unknown) => void) => {
          const l = this.layout();
          setUniform("uTime", this.time.now / 1000);
          setUniform("uResolution", [l.w, l.h - l.waterline]);
          setUniform("uBobber", (this.bobberX - 0) / Math.max(1, l.w));
        },
      }, 0, L.waterline, L.w, L.h - L.waterline).setOrigin(0, 0);
      this.g = this.add.graphics();

      const dot = this.make.graphics({}, false);
      dot.fillStyle(0xdff4ff, 1).fillRect(0, 0, 3, 3);
      dot.generateTexture("spray", 3, 3);
      dot.destroy();
      this.spray = this.add.particles(0, 0, "spray", {
        lifespan: 700, speed: { min: 60, max: 170 }, angle: { min: 200, max: 340 }, gravityY: 380,
        scale: { start: 1.6, end: 0.4 }, alpha: { start: 1, end: 0 }, emitting: false,
      });
      this.bobberX = L.near;
      this.bobberY = L.waterline;
      this.drawSky();
      this.scale.on("resize", () => {
        const l = this.layout();
        this.water?.setPosition(0, l.waterline).setSize(l.w, l.h - l.waterline);
        this.drawSky();
      });
    }

    private drawSky() {
      const { w, waterline } = this.layout();
      const sky = this.sky!;
      sky.clear();
      const bands = 12;
      for (let i = 0; i < bands; i++) {
        sky.fillStyle(lerpColor(SKY_TOP, SKY_LOW, i / (bands - 1)), 1);
        sky.fillRect(0, Math.floor((waterline * i) / bands), w, Math.ceil(waterline / bands) + 1);
      }
      sky.fillStyle(0xffd79a, 0.9).fillCircle(w * 0.72, waterline - 10, 34); // the sun sitting on the water
    }

    update(time: number, delta: number) {
      const L = this.layout();
      const dt = Math.min(0.05, delta / 1000);
      const phase = bridge.phase ?? 0;
      const power = bridge.power ?? 0;
      const reeled = bridge.reeled ?? 0;
      const tension = bridge.tension ?? 0;
      const run = bridge.run ?? 0;

      // Effects fired by the page (counters, so each change plays once).
      const at = () => ({ x: this.bobberX, y: L.waterline });
      if ((bridge.splash ?? 0) !== this.seen.splash) {
        this.seen.splash = bridge.splash ?? 0;
        this.spray?.explode(18, at().x, at().y);
      }
      if ((bridge.snap ?? 0) !== this.seen.snap) {
        this.seen.snap = bridge.snap ?? 0;
        this.jolt = 1;
      }
      if ((bridge.caught ?? 0) !== this.seen.caught) {
        this.seen.caught = bridge.caught ?? 0;
        this.spray?.explode(30, L.near - 20, L.waterline);
      }
      this.jolt = Math.max(0, this.jolt - dt * 2.5);

      // Where the bobber is: flies out to the throw, comes in as the fish is reeled.
      const thrown = L.near + (L.far - L.near) * power;
      let tx = L.near, ty = L.waterline - 2;
      if (phase === PHASE.waiting || phase === PHASE.bite) {
        tx = thrown;
        ty = L.waterline - 2 + Math.sin(time / 380) * 2 + (phase === PHASE.bite ? 9 + Math.sin(time / 50) * 3 : 0);
      } else if (phase === PHASE.fight) {
        tx = L.near + (thrown - L.near) * (1 - reeled);
        ty = L.waterline + 4 + tension * 6;
      } else if (phase === PHASE.charging) {
        tx = L.jetty - 8; // reeled up to the rod tip, swinging back
        ty = L.waterline - 70 - power * 30;
      }
      const ease = phase === PHASE.waiting ? 0.06 : 0.25;
      this.bobberX += (tx - this.bobberX) * Math.min(1, ease * delta / 16);
      this.bobberY += (ty - this.bobberY) * Math.min(1, ease * 1.4 * delta / 16);
      const wantShadow = run === -1 ? -1 : run === 1 ? 1 : run === 2 ? Math.sin(time / 90) : 0;
      this.shadow += (wantShadow - this.shadow) * Math.min(1, delta / 140);

      const g = this.g!;
      g.clear();
      // The jetty and its posts.
      g.fillStyle(WOOD, 1).fillRect(0, L.waterline - 26, L.jetty, 12);
      g.fillStyle(WOOD_DARK, 1);
      for (let x = 10; x < L.jetty; x += 38) g.fillRect(x, L.waterline - 14, 8, 40);
      // The angler: a body, a head and a hat (simple shapes until the art lands).
      const ax = L.jetty - 46, ay = L.waterline - 26;
      g.fillStyle(0x2f5d8a, 1).fillRect(ax - 9, ay - 38, 18, 38);
      g.fillStyle(0xf1c79b, 1).fillCircle(ax, ay - 46, 9);
      g.fillStyle(0xd9b45a, 1).fillRect(ax - 13, ay - 56, 26, 5).fillRect(ax - 7, ay - 63, 14, 8);
      // The rod: bends with the tension, shakes after a snap.
      const shake = this.jolt * Math.sin(time / 20) * 6;
      const hand = { x: ax + 8, y: ay - 28 };
      const tip = { x: hand.x + 70, y: hand.y - 58 + tension * 34 + (phase === PHASE.charging ? -power * 20 : 0) + shake };
      g.lineStyle(3, WOOD_DARK, 1).lineBetween(hand.x, hand.y, tip.x, tip.y);
      // The line: a sagging curve from the tip to the bobber (it pulls straight under tension).
      if (phase !== PHASE.idle && phase !== PHASE.over) {
        const sag = phase === PHASE.fight ? 30 * (1 - tension) : phase === PHASE.charging ? 4 : 40;
        g.lineStyle(1, LINE, 0.9).beginPath();
        g.moveTo(tip.x, tip.y);
        for (let i = 1; i <= 16; i++) {
          const t = i / 16;
          const x = tip.x + (this.bobberX - tip.x) * t;
          const y = tip.y + (this.bobberY - tip.y) * t + Math.sin(t * Math.PI) * sag;
          g.lineTo(x, y);
        }
        g.strokePath();
        // The bobber, and in a fight the fish's shadow under the water.
        if (phase === PHASE.fight) {
          g.fillStyle(0x02101c, 0.45).fillEllipse(this.bobberX + this.shadow * 46, L.waterline + 22, 54, 14);
        }
        g.fillStyle(0xffffff, 1).fillCircle(this.bobberX, this.bobberY - 3, 5);
        g.fillStyle(BOBBER, 1).fillCircle(this.bobberX, this.bobberY + 1, 5);
        if (phase === PHASE.bite) { // rings spreading from the bite
          const r = 8 + ((time / 12) % 26);
          g.lineStyle(2, 0xdff4ff, 1 - r / 34).strokeEllipse(this.bobberX, L.waterline + 2, r * 2.4, r * 0.7);
        }
      }
    }
  };
