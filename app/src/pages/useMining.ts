// The mining rules as a hook: the run's state, the server calls, the strike queue, the chain and the sounds. Mine.tsx (the full page)
// and SceneMining.tsx (mining in place in a location scene) are two faces over it; each says how a result LOOKS through `look`.
import type { MutableRef } from "preact/hooks";
import { useEffect, useRef, useState } from "preact/hooks";
import { get, LoggedOut, post } from "../api";
import { sfx } from "../sfx";
import type { Item, MineEvent, MineState, Site } from "../types";
import { landing, type StrikeControl } from "./StrikeBar";

const MAX_QUEUED = 8; // presses waiting for the server; a spammer's extra presses wait their turn instead of vanishing

/** How the host shows things. All optional; read through a ref so they are never stale. */
export interface MineLook {
  target?: () => Element | null; // where a strike lands on screen (read just before the request goes out)
  onPress?: (quality: number, kind: "perfect" | "good" | "miss", word: string) => void;
  onResult?: (next: MineState, event: MineEvent | null | undefined, picked: Element | null) => void;
}

export const plain = (s: string) => s.replace(/<a?:\w+:\d+>/g, "").trim();
export const items = (list?: Item[]) => (list ?? []).map((i) => `${i.quantity ?? ""} ${i.name}`.trim()).join(", ");

/** One short line per thing a dig did, for the toast stack. */
export function describe(e: MineEvent): string[] {
  const lines: string[] = [];
  if (e.collapsed) lines.push(`Collapse! Lost ${items(e.lost) || "nothing"}`);
  if (e.wyrmhole) lines.push("You broke into a wyrmhole!");
  if (e.second_wind) lines.push("Second Wind! The rock holds: brace now (R)");
  if (e.lifeline) lines.push("Lifeline! The reactor held the tunnel");
  if (e.found?.length) lines.push(items(e.found));
  if (e.vented) lines.push("A vent: the pressure drops");
  if (e.caches) lines.push("Supplies: +1 brace");
  if (e.milestone) lines.push(`Checkpoint at row ${e.milestone}: your pack is safe`);
  if (e.vault?.length) lines.push(`The vault: ${items(e.vault)}`);
  if (e.kind === "brace") lines.push("You brace the tunnel");
  if (e.kind === "bomb" && !e.collapsed) lines.push("Boom!");
  return lines;
}

export function useMining(onBanked: () => void, onLoggedOut: () => void, look: MutableRef<MineLook>, want?: string) {
  const [state, setState] = useState<MineState | null>(null);
  const [sites, setSites] = useState<Site[]>([]);
  const [site, setSite] = useState<string>("");
  const [hint, setHint] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [toasts, setToasts] = useState<{ id: number; text: string }[]>([]);
  const [chain, setChain] = useState(0);
  const [ready, setReady] = useState(false); // the first state has arrived
  const strike = useRef<StrikeControl>({ press: () => 0 });
  const busy = useRef(false);
  const chainTimer = useRef(0);
  const digs = useRef<number[]>([]); // the qualities of presses still waiting to go to the server

  const fail = (e: unknown) => (e instanceof LoggedOut ? onLoggedOut() : setError((e as Error).message));

  useEffect(() => {
    get<{ sites: Site[]; hint: string | null }>("/mining/sites").then((r) => {
      setSites(r.sites);
      setHint(r.hint);
      setSite((s) => s || (want && r.sites.some((x) => x.id === want) ? want : r.sites[r.sites.length - 1]?.id) || "");
    }).catch(fail);
    get<MineState>("/mining/run").then((s) => { setState(s); setReady(true); }).catch(fail);
    return () => clearTimeout(chainTimer.current);
  }, []);

  const toast = (lines: string[]) => {
    const now = Date.now();
    const fresh = lines.map((text, i) => ({ id: now + i, text }));
    setToasts((t) => [...fresh, ...t].slice(0, 4));
    setTimeout(() => setToasts((t) => t.filter((x) => !fresh.some((f) => f.id === x.id))), 3500);
  };

  /** Applies a server reply: the new state, the toast, the sounds, and banking. */
  const settle = (next: MineState, picked: Element | null) => {
    setState(next);
    const event = next.event;
    if (event?.kind === "dig") {
      // the chain is the server's; the page just shows it, and lets it lapse on screen when the window runs out
      setChain(event.chain ?? 0);
      clearTimeout(chainTimer.current);
      chainTimer.current = window.setTimeout(() => setChain(0), (next.run?.strike.chain_window ?? 2.5) * 1000);
    }
    if (event) {
      toast(describe(event));
      if (event.collapsed) sfx("crash");
      else if (event.found?.length) sfx(event.found.some((i) => i.rare || i.rarity >= 5) ? "rare" : "loot");
    }
    look.current.onResult?.(next, event, picked);
    if (next.run?.finished) onBanked();
  };

  const act = async (path: string, body: unknown = {}) => {
    if (busy.current) return; // one action at a time
    busy.current = true;
    setError(null);
    const picked = look.current.target?.() ?? null;
    try {
      settle(await post<MineState>(path, body), picked);
    } catch (e) {
      fail(e);
    } finally {
      busy.current = false;
      if (digs.current.length) void drain(); // presses that came in while this was on its way
    }
  };

  // Every press digs, one request at a time, in order. A press that lands while a request is on its way waits in the queue
  // rather than being dropped, so a spammer's presses all count.
  const drain = async () => {
    if (busy.current) return; // act() drains the queue when it finishes
    busy.current = true;
    setError(null);
    try {
      while (digs.current.length) {
        const quality = digs.current.shift() ?? 0;
        const picked = look.current.target?.() ?? null;
        const next = await post<MineState>("/mining/dig", { strike: Math.round(quality * 1000) / 1000 });
        settle(next, picked);
        if (next.run?.finished) { digs.current = []; break; } // the run is over: the rest of the presses have nothing to dig
      }
    } catch (e) {
      digs.current = [];
      fail(e);
    } finally {
      busy.current = false;
    }
  };

  const start = () => act("/mining/start", { location: site || null });
  const dig = () => {
    // The press is judged now, against the marker as it is, so a quick strike counts from the moment of the press.
    const quality = strike.current.press();
    const { word, kind } = landing(quality);
    sfx("chop", 0.95 + Math.random() * 0.1);
    sfx(kind === "miss" ? "miss" : kind);
    look.current.onPress?.(quality, kind, word);
    digs.current.push(quality);
    if (digs.current.length > MAX_QUEUED) digs.current.shift();
    void drain();
  };

  const run = state?.run;
  const running = !!run && !run.finished;
  return { state, run, running, ready, sites, site, setSite, hint, error, setError, toasts, chain, strike: strike.current, act, start, dig,
    move: (step: number) => act("/mining/move", { step }), settle };
}
