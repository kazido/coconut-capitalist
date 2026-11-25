// The mine's background: a rock wall lit by a flickering lantern, with a soft vignette and dust drifting in the light. One small
// fragment shader (WebGL) + a few particles. Light on purpose: it sits behind the page and must never make text hard to read.
// The page writes `bridge.lanternX/lanternY` (0..1, where the pick is) and `bridge.danger` (0..1, pressure): the light follows the
// pick and turns redder and shakier as the mine gets dangerous. Nothing gameplay-critical is drawn here (the rule for every effect).
import type { SceneFactory } from "../PhaserView";

const FRAGMENT = `
#pragma phaserTemplate(shaderName)
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 outTexCoord;
uniform float uTime;
uniform vec2 uResolution;
uniform vec2 uLantern;   // 0..1, y down (page coordinates)
uniform float uDanger;   // 0..1

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}
float fbm(vec2 p) {
  float v = 0.0, a = 0.5;
  for (int i = 0; i < 5; i++) { v += a * noise(p); p *= 2.03; a *= 0.5; }
  return v;
}

void main() {
  vec2 uv = vec2(outTexCoord.x, 1.0 - outTexCoord.y);       // y down, like the page
  vec2 px = uv * uResolution;
  float aspect = uResolution.x / max(uResolution.y, 1.0);

  // Rock: layered noise, a few darker strata, chunky (snapped to 4px so it sits with the pixel art).
  vec2 snapped = floor(px / 4.0) * 4.0 / 220.0;
  float rock = fbm(snapped * vec2(1.0, 1.6));
  float strata = smoothstep(0.3, 0.5, fract(snapped.y * 1.3 + rock * 1.4)) * 0.05;
  vec3 col = mix(vec3(0.09, 0.065, 0.045), vec3(0.24, 0.18, 0.12), rock) - strata;

  // The lantern: warm light around the pick, flickering; redder and shakier under pressure.
  float flicker = 0.92 + 0.05 * sin(uTime * 7.3) + 0.03 * sin(uTime * 13.1 + 1.7) + uDanger * 0.06 * sin(uTime * 31.0);
  vec2 d = (uv - uLantern) * vec2(aspect, 1.0);
  float light = (exp(-dot(d, d) * 16.0) + 0.35 * exp(-dot(d, d) * 3.0)) * flicker;
  vec3 warm = mix(vec3(1.0, 0.72, 0.38), vec3(1.0, 0.38, 0.25), uDanger);
  col = col * (0.3 + 1.5 * light) + warm * light * 0.22;

  // Vignette: the edges of the cave fall away into the dark.
  vec2 v = uv - 0.5;
  col *= smoothstep(0.95, 0.25, length(v * vec2(aspect * 0.8, 1.0)));

  gl_FragColor = vec4(col, 1.0);
}
`;

export const mineBackdrop: SceneFactory = (Phaser, bridge) =>
  class MineBackdrop extends Phaser.Scene {
    private shader?: Phaser.GameObjects.Shader;
    private lantern = new Phaser.Math.Vector2(0.5, 0.35);
    private dust?: Phaser.GameObjects.Particles.ParticleEmitter;

    constructor() {
      super("mine-backdrop");
    }

    create() {
      const { width, height } = this.scale;
      this.shader = this.add.shader({
        name: "mine-lantern",
        fragmentSource: FRAGMENT,
        setupUniforms: (setUniform: (name: string, value: unknown) => void) => {
          setUniform("uTime", this.time.now / 1000);
          setUniform("uResolution", [this.scale.width, this.scale.height]);
          setUniform("uLantern", [this.lantern.x, this.lantern.y]);
          setUniform("uDanger", bridge.danger ?? 0);
        },
      }, 0, 0, width, height).setOrigin(0, 0);

      // Dust motes: tiny squares drifting up through the lantern light.
      const g = this.make.graphics({}, false);
      g.fillStyle(0xffe2b0, 1).fillRect(0, 0, 3, 3);
      g.generateTexture("mote", 3, 3);
      g.destroy();
      this.dust = this.add.particles(0, 0, "mote", {
        x: { min: 0, max: width },
        y: { min: 0, max: height },
        lifespan: { min: 4000, max: 9000 },
        speedY: { min: -14, max: -4 },
        speedX: { min: -6, max: 6 },
        alpha: { onUpdate: (_p: unknown, _k: string, t: number) => Math.sin(t * Math.PI) * 0.55 },  // fade in, then out
        scale: { min: 0.6, max: 1.4 },
        frequency: 140,
        quantity: 1,
      });

      this.scale.on("resize", (size: Phaser.Structs.Size) => {
        this.shader?.setSize(size.width, size.height);
        this.dust?.setEmitZone({ type: "random", source: new Phaser.Geom.Rectangle(0, 0, size.width, size.height) } as never);
      });
    }

    update(_time: number, delta: number) {
      // Ease the light toward the pick, so it glides instead of jumping between columns.
      const k = Math.min(1, delta / 180);
      this.lantern.x += ((bridge.lanternX ?? 0.5) - this.lantern.x) * k;
      this.lantern.y += ((bridge.lanternY ?? 0.35) - this.lantern.y) * k;
      if (this.dust) this.dust.frequency = 140 - 90 * (bridge.danger ?? 0); // more dust falls as the pressure climbs
    }
  };
