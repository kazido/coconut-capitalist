import { useEffect, useRef, useState } from "preact/hooks";
import { liveUrl } from "./api";
import { Icon } from "./Icon";
import type { LiveEvent } from "./types";

type Line = Extract<LiveEvent, { type: "chat" | "drop" }>;

/** Chat + everyone's rare drops, live. Reconnects by itself if the server restarts. */
export function Feed({ me, onLoggedOut }: { me: string; onLoggedOut: () => void }) {
  const [lines, setLines] = useState<Line[]>([]);
  const [online, setOnline] = useState<string[]>([]);
  const [connected, setConnected] = useState(false);
  const [text, setText] = useState("");
  const socket = useRef<WebSocket | null>(null);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let stopped = false;
    let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      const ws = new WebSocket(liveUrl());
      socket.current = ws;
      ws.onopen = () => setConnected(true);
      ws.onclose = (e) => {
        setConnected(false);
        if (e.code === 4401) return onLoggedOut();
        if (!stopped) retry = setTimeout(connect, 3000);
      };
      ws.onmessage = (m) => {
        const event = JSON.parse(m.data) as LiveEvent;
        if (event.type === "history") setLines(event.events.filter((e): e is Line => e.type === "chat" || e.type === "drop"));
        else if (event.type === "presence") setOnline(event.online);
        else setLines((l) => [...l, event].slice(-100));
      };
    };
    connect();
    return () => { stopped = true; clearTimeout(retry); socket.current?.close(); };
  }, []);

  useEffect(() => { list.current?.scrollTo(0, list.current.scrollHeight); }, [lines]);

  const send = (e: Event) => {
    e.preventDefault();
    if (!text.trim() || socket.current?.readyState !== WebSocket.OPEN) return;
    socket.current.send(JSON.stringify({ type: "chat", text }));
    setText("");
  };

  return (
    <aside class="feed card">
      <div class="row spread">
        <h3>💬 Island chat</h3>
        <span class={`dot ${connected ? "on" : ""}`} title={connected ? "Connected" : "Reconnecting…"} />
      </div>
      <div class="muted small">{online.length} online: {online.join(", ") || "nobody"}</div>
      <div class="feed-lines" ref={list}>
        {lines.length === 0 && <div class="muted small">Rare finds and chat show up here.</div>}
        {lines.map((l) =>
          l.type === "chat" ? (
            <div class={`line ${l.name === me ? "mine" : ""}`}><b>{l.name}</b> {l.text}</div>
          ) : (
            <div class={`line drop level-${l.level}`}>
              <Icon icon={l.item.icon} size={18} /> <b>{l.name}</b> found {l.item.quantity ?? ""} <b>{l.item.name}</b>{l.level >= 2 ? "!!" : "!"}
            </div>
          ),
        )}
      </div>
      <form class="row" onSubmit={send}>
        <input value={text} maxLength={300} placeholder="Say something" onInput={(e) => setText(e.currentTarget.value)} />
        <button class="primary small">Send</button>
      </form>
    </aside>
  );
}
