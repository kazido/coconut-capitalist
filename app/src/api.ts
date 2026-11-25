// Talks to the game server (coconut-capitalist/cococap/api). Every rule lives on the server; this only sends what the player did.

export const API_URL: string = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8765";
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
export class GameError extends Error {}
/** The session is gone: back to the log-in page. */
export class LoggedOut extends Error {}

export async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const token = savedToken();
  let response: Response;
  try {
    response = await fetch(API_URL + path, {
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
    throw new GameError(data.error ?? (typeof data.detail === "string" ? data.detail : "Something went wrong on the server."));
  }
  return data as T;
}

export const get = <T>(path: string) => call<T>("GET", path);
export const post = <T>(path: string, body: unknown = {}) => call<T>("POST", path, body);

export function liveUrl(): string {
  return API_URL.replace(/^http/, "ws") + "/ws?token=" + encodeURIComponent(savedToken() ?? "");
}
