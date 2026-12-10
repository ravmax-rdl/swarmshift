import { useSyncExternalStore } from "react";

// The viewer's three layouts, on Tailwind's md and xl breakpoints:
//   wide   (1280 px and up): dispatcher | floor | inspector, as in Figma's desktop screens.
//   medium (768–1279 px):    floor | inspector; the dispatcher moves into the inspector's Queue tab.
//   narrow (under 768 px):   the floor, with the panels as a sheet over it (Figma's mobile screens).
export type Layout = "wide" | "medium" | "narrow";

export const WIDE_PX = 1280;
export const MEDIUM_PX = 768;

export function layoutFor(width: number): Layout {
  return width >= WIDE_PX ? "wide" : width >= MEDIUM_PX ? "medium" : "narrow";
}

function subscribe(onChange: () => void): () => void {
  const queries = [WIDE_PX, MEDIUM_PX].map((px) => window.matchMedia(`(min-width: ${px}px)`));
  for (const q of queries) q.addEventListener("change", onChange);
  return () => {
    for (const q of queries) q.removeEventListener("change", onChange);
  };
}

const current = (): Layout => layoutFor(window.innerWidth);

export function useLayout(): Layout {
  return useSyncExternalStore(subscribe, current, () => "wide");
}
