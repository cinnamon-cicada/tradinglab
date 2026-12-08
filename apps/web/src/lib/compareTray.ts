"use client";

import { useCallback, useSyncExternalStore } from "react";

/** Narratives pinned for comparison, kept in localStorage and shared by every component on the page. */
export const MAX_COMPARE = 4;
const KEY = "tradinglab.compare";
const EMPTY: string[] = [];
const listeners = new Set<() => void>();
let cache: { raw: string | null; ids: string[] } = { raw: null, ids: EMPTY };

function read(): string[] {
  const raw = window.localStorage.getItem(KEY);
  if (raw !== cache.raw) {
    let ids: string[] = EMPTY;
    try {
      const parsed = JSON.parse(raw ?? "[]");
      if (Array.isArray(parsed)) ids = parsed.filter((v): v is string => typeof v === "string").slice(0, MAX_COMPARE);
    } catch {
      // A corrupt value simply resets the tray.
    }
    cache = { raw, ids };
  }
  return cache.ids;
}

function write(ids: string[]) {
  window.localStorage.setItem(KEY, JSON.stringify(ids));
  listeners.forEach((notify) => notify());
}

function subscribe(notify: () => void) {
  listeners.add(notify);
  window.addEventListener("storage", notify);
  return () => {
    listeners.delete(notify);
    window.removeEventListener("storage", notify);
  };
}

export function useCompareTray() {
  const ids = useSyncExternalStore(subscribe, read, () => EMPTY);
  const toggle = useCallback((id: string) => {
    const current = read();
    if (current.includes(id)) write(current.filter((v) => v !== id));
    else if (current.length < MAX_COMPARE) write([...current, id]);
  }, []);
  const clear = useCallback(() => write([]), []);
  return { ids, toggle, clear, full: ids.length >= MAX_COMPARE };
}
