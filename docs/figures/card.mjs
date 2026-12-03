// Wrap an anatomy figure in a framed card with rounded corners baked into the SVG.
// GitHub strips CSS from README images, so the rounding has to be part of the image.
import * as k from "./kit/iso-kit.mjs";

const THEMES = {
  dark: { card: "#131313", edge: "#262626", strong: "#e6e6e6", text: "#a3a3a3", muted: "#6e6e6e" },
  light: { card: "#fbfbfa", edge: "#e2e2df", strong: "#18181a", text: "#57575a", muted: "#8c8c90" },
};
const MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace";
const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function cardSvg({ theme, fig, title, readout, hint, label, width, height, body, radius = 22 }) {
  const t = THEMES[theme];
  const pad = 22;
  const top = 46;
  const bottom = 40;
  const W = width + pad * 2;
  const H = height + top + bottom;
  const inner = k.figureSvg({ width, height, label, body, standalone: theme });
  const placed = inner.replace("<svg", `<svg x="${pad}" y="${top}" width="${width}" height="${height}"`);
  const text = (x, y, s, fill, anchor = "start", size = 12) =>
    `<text x="${x}" y="${y}" fill="${fill}" font-family="${MONO}" font-size="${size}" text-anchor="${anchor}">${esc(s)}</text>`;
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="${esc(label)}">`,
    `<defs><clipPath id="round"><rect width="${W}" height="${H}" rx="${radius}"/></clipPath></defs>`,
    `<g clip-path="url(#round)">`,
    `<rect width="${W}" height="${H}" fill="${t.card}"/>`,
    text(pad, 30, fig, t.muted),
    text(W - pad, 30, title, t.strong, "end", 13),
    placed,
    text(pad, H - 16, hint, t.muted, "start", 11),
    text(W - pad, H - 16, readout, t.text, "end", 11),
    `</g>`,
    `<rect x="0.5" y="0.5" width="${W - 1}" height="${H - 1}" rx="${radius - 0.5}" fill="none" stroke="${t.edge}"/>`,
    `</svg>`,
  ].join("");
}
