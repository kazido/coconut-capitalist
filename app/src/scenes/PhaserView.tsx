// Hosts one Phaser game (WebGL) inside a Preact page. Phaser is loaded only when a scene needs it (its own chunk), and the game is
// destroyed when the page goes away. With low effects on, nothing is started: the scene's CSS fallback shows instead.
// `bridge` is a plain object the page writes and the scene reads every frame (pressure, where the lantern is...), so the page never
// has to reach into Phaser.
import { useEffect, useRef } from "preact/hooks";
import type PhaserNS from "phaser";

export type SceneFactory = (Phaser: typeof PhaserNS, bridge: Record<string, number>) => PhaserNS.Types.Scenes.SceneType;

export function PhaserView({ scene, bridge, paused, off, fallbackClass = "" }: {
  scene: SceneFactory;
  bridge: Record<string, number>;
  paused: boolean;
  off: boolean; // low effects: draw the CSS fallback instead
  fallbackClass?: string;
}) {
  const host = useRef<HTMLDivElement>(null);
  const game = useRef<PhaserNS.Game | null>(null);

  useEffect(() => {
    if (off || !host.current) return;
    let cancelled = false;
    import("phaser").then((mod) => {
      const Phaser = (mod.default ?? mod) as typeof PhaserNS;
      if (cancelled || !host.current) return;
      game.current = new Phaser.Game({
        type: Phaser.WEBGL,
        parent: host.current,
        transparent: true,
        banner: false,
        scale: { mode: Phaser.Scale.RESIZE, width: host.current.clientWidth, height: host.current.clientHeight },
        render: { antialias: false, pixelArt: true, powerPreference: "low-power" },
        audio: { noAudio: true },
        input: { keyboard: false }, // keys go through ui/keys.tsx, the one keymap
        scene: scene(Phaser, bridge),
      });
    }).catch(() => { /* no WebGL: the fallback background stays */ });
    return () => {
      cancelled = true;
      game.current?.destroy(true);
      game.current = null;
    };
  }, [off]);

  useEffect(() => {
    const g = game.current;
    if (!g) return;
    if (paused) g.pause();
    else g.resume();
  }, [paused]);

  return <div ref={host} class={`phaser-host ${off ? `fallback ${fallbackClass}` : ""}`} />;
}
