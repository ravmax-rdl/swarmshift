// The Figma file's design tokens (Nexus 2.0 → Foundations: the "SS Color" collection, Light
// and Dark modes), for code that can't read CSS: the PixiJS floor. The CSS custom properties in
// app.css carry the same values; tests/tokens.test.ts keeps the two in step.

export type Theme = "light" | "dark";

export const COLOR_TOKENS = {
  "bg-default": ["#ffffff", "#0a0a0a"],
  "bg-subtle": ["#fafafa", "#0f0f0f"],
  "bg-muted": ["#f4f4f5", "#1a1a1a"],
  "bg-inverse": ["#0a0a0a", "#ffffff"],
  "surface-raised": ["#ffffff", "#141414"],
  "surface-hover": ["#f4f4f5", "#1a1a1a"],
  "surface-active": ["#ededed", "#232323"],
  "border-subtle": ["#ededed", "#1a1a1a"],
  "border-default": ["#e4e4e4", "#2e2e2e"],
  "border-strong": ["#d4d4d4", "#4d4d4d"],
  "border-focus": ["#ff6b00", "#ff6b00"],
  "text-primary": ["#0a0a0a", "#fafafa"],
  "text-secondary": ["#6b6b6b", "#a3a3a3"],
  "text-tertiary": ["#8a8a8a", "#6b6b6b"],
  "text-disabled": ["#a3a3a3", "#4d4d4d"],
  "text-inverse": ["#ffffff", "#0a0a0a"],
  "text-on-accent": ["#0a0a0a", "#0a0a0a"],
  "text-accent": ["#c24a00", "#ff8c3b"],
  "text-danger": ["#d2272e", "#ff6369"],
  "text-success": ["#1f8a3f", "#4cc26b"],
  "text-warn": ["#b87500", "#ffb020"],
  "action-primary": ["#0a0a0a", "#ffffff"],
  "action-primary-hover": ["#2e2e2e", "#e4e4e4"],
  "action-disabled": ["#f4f4f5", "#1a1a1a"],
  "accent-default": ["#ff6b00", "#ff6b00"],
  "accent-hover": ["#e85d00", "#ff8c3b"],
  "accent-subtle": ["#fff5ed", "#2b1200"],
  "accent-border": ["#ffcfa8", "#5c2300"],
  "danger-default": ["#d2272e", "#ff6369"],
  "danger-subtle": ["#fdecec", "#3a1214"],
  "success-default": ["#1f8a3f", "#4cc26b"],
  "success-subtle": ["#e6f6ea", "#0e2a17"],
  "warn-default": ["#b87500", "#ffb020"],
  "warn-subtle": ["#fff4dc", "#3a2600"],
  "info-default": ["#2f6fde", "#8ab4ff"],
  "info-subtle": ["#e8f0ff", "#0f2347"],
  "viz-grid": ["#ededed", "#1a1a1a"],
  "viz-rack": ["#d4d4d4", "#2e2e2e"],
  "viz-agent": ["#0a0a0a", "#fafafa"],
  "viz-agent-idle": ["#a3a3a3", "#6b6b6b"],
  "viz-series-1": ["#ff6b00", "#ff6b00"],
  "viz-series-2": ["#0a0a0a", "#fafafa"],
  "viz-series-3": ["#a3a3a3", "#6b6b6b"],
  "viz-heat-1": ["#ffe8d5", "#2b1200"],
  "viz-heat-2": ["#ffcfa8", "#5c2300"],
  "viz-heat-3": ["#ff8c3b", "#c24a00"],
  "viz-heat-4": ["#e85d00", "#ff6b00"],
  "viz-policy-fifo": ["#6b6b6b", "#a3a3a3"],
  "viz-policy-greedy": ["#a3a3a3", "#6b6b6b"],
  "viz-policy-hungarian": ["#2f6fde", "#8ab4ff"],
  "viz-policy-swarmshift": ["#ff6b00", "#ff6b00"],
  "viz-gate-open": ["#1f8a3f", "#4cc26b"],
  "viz-gate-closed": ["#d2272e", "#ff6369"],
  "viz-gate-truck": ["#b87500", "#ffb020"],
} as const satisfies Record<string, readonly [string, string]>;

export type ColorToken = keyof typeof COLOR_TOKENS;

// A token's value in a theme, as a CSS hex string.
export function tokenHex(token: ColorToken, theme: Theme): string {
  return COLOR_TOKENS[token][theme === "light" ? 0 : 1];
}

// A token's value in a theme, as the number PixiJS takes.
export function tokenColor(token: ColorToken, theme: Theme): number {
  return Number.parseInt(tokenHex(token, theme).slice(1), 16);
}

// The policies' colours, the same in every chart and pane label.
export const POLICY_TOKEN: Record<string, ColorToken> = {
  fifo: "viz-policy-fifo",
  greedy: "viz-policy-greedy",
  hungarian: "viz-policy-hungarian",
  swarmshift: "viz-policy-swarmshift",
};

export const POLICY_NAME: Record<string, string> = {
  fifo: "FIFO",
  greedy: "Greedy",
  hungarian: "Hungarian",
  swarmshift: "Swarmshift",
};
