// A tiny hash router (#/mine, #/inventory/fish_cod): works the same in the browser, a hosted build and the Mac app (no server
// routes needed). Pages are listed in ORDER so a page transition knows whether it is going deeper (slide left) or back.
import { useEffect, useState } from "preact/hooks";

export type Page = "map" | "world" | "mine" | "fishing" | "inventory" | "tools" | "skills" | "settings" | "dev" | "editor" | "scene";
export const ORDER: Page[] = ["world", "map", "mine", "fishing", "inventory", "tools", "skills", "settings", "dev", "editor", "scene"];

export interface Route {
  page: Page;
  arg: string | null; // e.g. the selected item id, or the settings tab ("type-sheet")
}

export function parse(hash: string = location.hash): Route {
  const [page, arg] = hash.replace(/^#\/?/, "").split("/");
  if (page === "type-sheet") return { page: "settings", arg: "type-sheet" }; // the "hidden" route to the font picker
  return { page: (ORDER as string[]).includes(page) ? (page as Page) : "world", arg: arg ? decodeURIComponent(arg) : null }; // (the island is home)
}

export function go(page: Page, arg: string | null = null, replace = false): void {
  const hash = `#/${page}${arg ? `/${encodeURIComponent(arg)}` : ""}`;
  if (location.hash === hash) return;
  if (replace) history.replaceState(null, "", hash);
  else history.pushState(null, "", hash);
  window.dispatchEvent(new HashChangeEvent("hashchange"));
}

export function useRoute(): Route {
  const [route, setRoute] = useState(parse());
  useEffect(() => {
    const on = () => setRoute(parse());
    window.addEventListener("hashchange", on);
    window.addEventListener("popstate", on);
    return () => {
      window.removeEventListener("hashchange", on);
      window.removeEventListener("popstate", on);
    };
  }, []);
  return route;
}
