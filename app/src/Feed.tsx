import { useEffect, useRef, useState } from "preact/hooks";
import { liveUrl } from "./api";
import { ItemIcon } from "./ui/Icon";
import { Key, useKeys } from "./ui/keys";
import type { LiveEvent } from "./types";

type Line = Extract<LiveEvent, { type: "chat" | "drop" }>;

/**
 * Chat + everyone's rare drops, live. On the island it is DOCKED: always showing along the right, the room you hang out in. Elsewhere it
 * is a drawer. Enter jumps into the box (and opens the drawer); Enter sends and hands the keys back to the game; Esc leaves the box.
 * It stays connected while hidden, so the top bar can count what you missed. Reconnects by itself if the server restarts.
 */
export function Feed({ me, docked, open, onOpen, onClose, onUnread, onLoggedOut }: {
  me: string; docked: boolean; open: boolean; onOpen: () => void; onClose: () => void; onUnread: () => void; onLoggedOut: () => void;
}) {
  const [lines, setLines] = useState<Line[]>([]);
  const [online, setOnline] = useState<string[]>([]);
  const [connected, setConnected] = useState(false);
  const [text, setText] = useState("");
  const socket = useRef<WebSocket | null>(null);
  const list = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const unread = useRef(onUnread);
  unread.current = onUnread;

  const leave = () => { input.current?.blur(); onClose(); };
  useKeys("Chat", [{ keys: ["escape"], label: "Leave the chat box", run: leave, inInputs: true }], { active: open, modal: true });
  useEffect(() => { if (open) setTimeout(() => input.current?.focus({ preventScroll: true }), 50); else input.current?.blur(); }, [open]);

  useEffect(() => {
    let stopped = false;
    let retry: ReturnType<typeof setTimeout>;
    let wasOpen = false;
    const connect = () => {
      const ws = new WebSocket(liveUrl());
      socket.current = ws;
      ws.onopen = () => {
        // Dev hot reload: ./play restarts the game server on every edit to cococap/ or configs/. The socket coming back after a drop
        // means a fresh server (new rules, new maps), but pages fetched their data from the old one: reload the page so it all
        // refetches (the route is in the hash and the log-in in localStorage, so you land where you were).
        if (wasOpen && import.meta.env.DEV) return location.reload();
        wasOpen = true;
        setConnected(true);
      };
      ws.onclose = (e) => {
        setConnected(false);
        if (e.code === 4401) return onLoggedOut();
        if (!stopped) retry = setTimeout(connect, import.meta.env.DEV ? 1000 : 3000);
      };
      ws.onmessage = (m) => {
        const event = JSON.parse(m.data) as LiveEvent;
        if (event.type === "history") setLines(event.events.filter((e): e is Line => e.type === "chat" || e.type === "drop"));
        else if (event.type === "presence") setOnline(event.online);
        else {
          setLines((l) => [...l, event].slice(-100));
          unread.current();
        }
      };
    };
    connect();
    return () => { stopped = true; clearTimeout(retry); socket.current?.close(); };
  }, []);

  useEffect(() => { list.current?.scrollTo(0, list.current.scrollHeight); }, [lines]);

  const send = (e: Event) => {
    e.preventDefault();
    if (!text.trim()) return leave(); // Enter on an empty box just closes the chat
    if (socket.current?.readyState !== WebSocket.OPEN) return;
    socket.current.send(JSON.stringify({ type: "chat", text }));
    setText("");
    leave(); // (back to the game: its keys work again)
  };

  return (
    <aside class={`feed ${docked ? "docked" : `drawer ${open ? "open" : ""}`}`} aria-hidden={!docked && !open}>
      <div class="row spread">
        <h3 class="display">Island chat</h3>
        <div class="row">
          <span class={`dot ${connected ? "on" : ""}`} title={connected ? "Connected" : "Reconnecting…"} />
          {!docked && <button class="ghost small" onClick={leave}>Close <Key k="escape" /></button>}
        </div>
      </div>
      <div class="muted small">{online.length} online: {online.join(", ") || "nobody"}</div>
      <div class="feed-lines" ref={list}>
        {lines.length === 0 && <div class="muted small">Rare finds and chat show up here.</div>}
        {lines.map((l) =>
          l.type === "chat" ? (
            <div class={`line ${l.name === me ? "mine" : ""}`}><b>{l.name}</b> {l.text}</div>
          ) : (
            <div class={`line drop level-${l.level}`}>
              <ItemIcon item={l.item} size={28} /> <b>{l.name}</b> found {l.item.quantity ?? ""} <b>{l.item.name}</b>{l.level >= 2 ? "!!" : "!"}
            </div>
          ),
        )}
      </div>
      <form class="row" onSubmit={send}>
        <input ref={input} tabIndex={docked || open ? 0 : -1} value={text} maxLength={300} placeholder="Press Enter to chat"
          onFocus={onOpen} onBlur={() => !text && onClose()} onInput={(e) => setText(e.currentTarget.value)} />
        <button class="primary small">Send</button>
      </form>
    </aside>
  );
}
