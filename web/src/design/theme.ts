// Light or dark: ?theme= first (for takes and screenshots), then the viewer's last choice,
// then the system's. The class on <html> switches every --ss-* token; the floor rebuilds
// with the theme's colours.
import { useSyncExternalStore } from "react";
import type { Theme } from "./tokens";

const KEY = "swarmshift-theme";
const listeners = new Set<() => void>();

function initial(): Theme {
  if (typeof window === "undefined") return "dark";
  const asked = new URLSearchParams(window.location.search).get("theme");
  if (asked === "light" || asked === "dark") return asked;
  const stored = window.localStorage?.getItem(KEY);
  if (stored === "light" || stored === "dark") return stored;
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

let current: Theme = initial();

function apply(): void {
  if (typeof document !== "undefined") document.documentElement.classList.toggle("dark", current === "dark");
}
apply();

export function setTheme(theme: Theme): void {
  current = theme;
  window.localStorage?.setItem(KEY, theme);
  apply();
  for (const listener of listeners) listener();
}

export function useTheme(): Theme {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}
