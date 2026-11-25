// Talks to the game server (coconut-capitalist/cococap/api). Every rule lives on the server; this only sends what the player did.

import { settings } from "./settings";

/** The game server's address: a setting (Settings page), so the same build can talk to a local or a hosted server. */
export const apiUrl = (): string => settings().apiUrl.replace(/\/+$/, "");
export const API_VERSION = 1; // must match cococap/api/app.py API_VERSION

const TOKEN_KEY = "cococap.token";

export function savedToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function saveToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* private window: the player just logs in again next time */
  }
}

/** A refusal the player should read (a broken game rule, a wrong password...). */
export class GameError extends Error {
  /** Set when the player has no tool for that skill: the app offers Coco's tool instead of a plain warning. */
  noTool?: string;
}
/** The session is gone: back to the log-in page. */
export class LoggedOut extends Error {}

// A request that takes longer than a blink shows the hourglass cursor (CSS `html.busy`, art from the Pixel RPG Cursors pack).
let pending = 0;
let busyTimer: number | undefined;
function busy(delta: 1 | -1): void {
  pending += delta;
  window.clearTimeout(busyTimer);
  if (pending > 0) busyTimer = window.setTimeout(() => document.documentElement.classList.add("busy"), 400);
  else document.documentElement.classList.remove("busy");
}

export async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  busy(1);
  try {
    return await callInner<T>(method, path, body);
  } finally {
    busy(-1);
  }
}

async function callInner<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const token = savedToken();
  let response: Response;
  try {
    response = await fetch(apiUrl() + path, {
      method,
      headers: {
        ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new GameError("Can't reach the game server. Is it running?");
  }
  if (response.status === 401) {
    saveToken(null);
    throw new LoggedOut("Log in again.");
  }
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const err = new GameError(data.error ?? (typeof data.detail === "string" ? data.detail : "Something went wrong on the server."));
    if (typeof data.no_tool === "string") err.noTool = data.no_tool;
    throw err;
  }
  return data as T;
}

export const get = <T>(path: string) => call<T>("GET", path);
export const post = <T>(path: string, body: unknown = {}) => call<T>("POST", path, body);

export function liveUrl(): string {
  return apiUrl().replace(/^http/, "ws") + "/ws?token=" + encodeURIComponent(savedToken() ?? "");
}
