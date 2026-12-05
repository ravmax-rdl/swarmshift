// Fig 1: a single-file pick aisle. One picker stops at a face; the one behind waits in its
// slot; a third is held at the entry gate. Numbers match the lane rule in spec §5.2 and the
// tiny-floor test in tests/sim/test_motion.py (2 s hops, a 12 s pick, 12.0 s blocked).
// Build: node docs/figures/aisle.mjs  → aisle-dark.svg and aisle-light.svg
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { cardSvg } from "./card.mjs";
import * as k from "./kit/iso-kit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const WIDTH = 640;
const HEIGHT = 360;

const BAY = 22;
const BAYS = 5;
const LANE = BAY * BAYS;
const RACK_D = 12;
const HALF = 12; // half the lane width: single file, no passing
const PLATE = { x: -52, y: -44, w: LANE + 84, d: 88, r: 8 };
const PLATE_H = 10;
const FOOT_H = 4;
const LEVELS = [2, 21, 40];
const SHELF_H = 2;
const RACK_TOP = 58;
const CUT = 13; // the front rack is cut away above this height

const P = k.fitProjection(
  [...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0), [0, -HALF - RACK_D, RACK_TOP], [LANE, -HALF - RACK_D, RACK_TOP]],
  WIDTH,
  HEIGHT,
  { pad: 26, azimuth: 38 },
);
const depth = (x, y, z = 0) => k.depthOf([x, y, z], P);
// The rack at the smaller depth is the far one; it stays full height.
const BACK = depth(LANE / 2, -1) < depth(LANE / 2, 1) ? -1 : 1;
const rackY = (side) => (side < 0 ? -HALF - RACK_D : HALF);
const at = (pt) => k.iso(pt, P);
const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (pts, style) => k.dotsSvg(pts, style);
const byDepth = (items) => [...items].sort((a, b) => a.depth - b.depth);

function plate() {
  const out = [`<path class="iso-halo" d="${k.haloOf(PLATE, -PLATE_H - FOOT_H, PLATE_H, P)}"/>`];
  for (const [x, y] of [...k.corners(PLATE, 20)].sort((a, b) => depth(a[0], a[1]) - depth(b[0], b[1]))) {
    out.push(S(k.cylinder(x, y, 6, -PLATE_H - FOOT_H, 1.6, P, 24), { tone: "lo" }));
    out.push(S(k.cylinder(x, y, 4.6, -PLATE_H - FOOT_H + 1.6, FOOT_H - 1.6, P, 24), { tone: "mid" }));
  }
  out.push(S(k.slabOf(PLATE, -PLATE_H, PLATE_H, P, 8, 1.4), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(PLATE, 4.5), 0, P), { tone: "lo" }));
  const screws = k.corners(PLATE, 9);
  out.push(L(screws.map(([x, y]) => k.ring(x, y, 2, 0, P, 16)).join(""), { tone: "lo" }));
  out.push(D(screws.map(([x, y]) => at([x, y, 0])), { size: 0.5 }));
  // ruler strip along the near edge, one major tick per bay
  const sy = BACK < 0 ? PLATE.y + PLATE.d - 13 : PLATE.y + 6;
  const strip = { x: -2, y: sy, w: LANE + 4, d: 7, r: 1 };
  out.push(S(k.slabOf(strip, 0, 0.6, P, 3), { tone: "lo", crease: "none" }));
  const ticks = k.topTicks(0, LANE, BAY / 5, 5, sy + 0.8, 0.6, [2, 3.6], P);
  out.push(L(ticks.minor, { tone: "lo" }), L(ticks.major, { tone: "mid" }));
  // label plate with three rule lines, near the entry
  const label = { x: PLATE.x + 8, y: sy - 1, w: 26, d: 9, r: 1 };
  out.push(S(k.slabOf(label, 0, 0.8, P, 3, 0.2), { tone: "mid" }));
  for (const dy of [2.4, 4.5, 6.6]) {
    out.push(L(k.lineOnTop([label.x + 3, label.y + dy], [label.x + label.w - 3, label.y + dy], 0.8, P), { tone: "faint" }));
  }
  return out.join("");
}

function laneFloor() {
  const out = [];
  for (let i = 0; i < BAYS; i++) {
    const slot = { x: i * BAY + 1.2, y: -HALF + 1.5, w: BAY - 2.4, d: HALF * 2 - 3, r: 1.6 };
    out.push(S(k.slabOf(slot, 0, 0.8, P, 4, 0.2), { tone: i === 2 ? "hi" : "lo", crease: "none" }));
    out.push(L(k.planOutline(k.insetPlan(slot, 2.5), 0.8, P, 3), { tone: "faint" }));
    out.push(k.faceTextSvg(k.topMatrix([slot.x + 3.5, slot.y + 4.5], 0.8, P, "x"), `s0${i}`, { size: 2.6, tone: "mid" }));
  }
  // direction arrows engraved between slots: one-way aisle
  for (let i = 1; i < BAYS; i++) {
    const x = i * BAY;
    out.push(L(k.lineOnTop([x - 2, -3], [x + 1.5, 0], 0.1, P) + k.lineOnTop([x + 1.5, 0], [x - 2, 3], 0.1, P), { tone: "mid" }));
  }
  return out.join("");
}

function rack(side, height) {
  const y = rackY(side);
  const cut = height < RACK_TOP;
  const out = [];
  const levels = LEVELS.filter((z) => z < height);
  levels.forEach((z, li) => {
    out.push(S(k.slabOf({ x: -1.4, y, w: LANE + 2.8, d: RACK_D, r: 0.6 }, z, SHELF_H, P, 3, 0.3), { tone: "mid" }));
    const boxes = [];
    for (let b = 0; b < BAYS; b++) {
      for (const [dx, w, h] of [[2.2, 8.4, 9 + ((b + li) % 3) * 2], [11.6, 8.2, 8 + ((b * 2 + li) % 3) * 2.5]]) {
        const top = z + SHELF_H + h;
        if (cut && top > height) continue;
        const plan = { x: b * BAY + dx, y: y + 1.6, w, d: RACK_D - 3.2, r: 0.8 };
        const lit = side === BACK && b === 2 && li === 0 && dx > 5;
        boxes.push({ depth: depth(plan.x + w / 2, plan.y + plan.d / 2, z), svg: S(k.slabOf(plan, z + SHELF_H, h, P, 3, 0.5), lit ? { tone: "hi", lit: true } : { tone: "mid" }) + L(k.planOutline(k.insetPlan(plan, 1.6), top, P, 3), { tone: "faint" }) });
      }
    }
    out.push(...byDepth(boxes).map((b) => b.svg));
  });
  // each frame is two thin posts (front and back of the rack), with a foot plate under each
  const uprights = [];
  for (let b = 0; b <= BAYS; b++) {
    for (const py of [y, y + RACK_D - 2.2]) {
      const plan = { x: b * BAY - 1.1, y: py, w: 2.2, d: 2.2, r: 0.3 };
      const foot = { x: b * BAY - 2, y: py - 0.9, w: 4, d: 4, r: 0.6 };
      const svg = S(k.slabOf(foot, 0, 0.8, P, 2), { tone: "lo" }) +
        S(k.slabOf(plan, 0.8, height - 0.8, P, 2, 0.2), { tone: "mid" }) +
        D(LEVELS.filter((z) => z < height).map((z) => at([b * BAY, py + 1.1, z + SHELF_H + 1.2])), { size: 0.35 }) +
        (cut ? L(k.planOutline(k.insetPlan(plan, 0.4), height, P, 2), { tone: "lo" }) : "");
      uprights.push({ depth: depth(b * BAY, py + 1.1), svg });
    }
  }
  out.push(...byDepth(uprights).map((u) => u.svg));
  if (!cut) {
    out.push(S(k.slabOf({ x: -1.4, y, w: LANE + 2.8, d: RACK_D, r: 0.6 }, RACK_TOP, 2, P, 3, 0.3), { tone: "mid" }));
  }
  return out.join("");
}

function picker(x, y, { lit = false, tone = "mid", reach = 0 } = {}) {
  const out = [`<path class="iso-halo" d="${k.haloOf({ x: x - 5, y: y - 5, w: 10, d: 10, r: 5 }, 0.8, 0.1, P)}" style="filter:blur(2px)"/>`];
  out.push(S(k.cylinder(x, y, 5, 0.8, 1.4, P, 28), { tone: "lo" }));
  out.push(S(k.cylinder(x, y, 3.4, 2.2, 13, P, 28, 0.6), lit ? { tone: "hi", lit: true } : { tone }));
  out.push(L(k.sideArc(x, y, 3.4, 9, P, 16), { tone: "faint" }));
  out.push(S(k.cylinder(x, y, 2.6, 15.6, 4.6, P, 24, 0.8), lit ? { tone: "hi", lit: true } : { tone }));
  if (reach) {
    const arm = { x: x - 0.9, y: reach < 0 ? y - HALF + 1 : y + 2, w: 1.8, d: HALF - 3, r: 0.8 };
    out.push(S(k.slabOf(arm, 11, 1.8, P, 2), lit ? { tone: "hi", lit: true } : { tone }));
  }
  return out.join("");
}

function gate() {
  const gx = -9;
  const posts = [-HALF + 1, HALF - 1].map((y) => ({
    depth: depth(gx, y),
    svg: S(k.cylinder(gx, y, 2.4, 0.8, 1.2, P, 20), { tone: "lo" }) + S(k.cylinder(gx, y, 1.5, 2, 22, P, 20), { tone: "mid" }) + S(k.cylinder(gx, y, 2, 24, 2, P, 20), { tone: "mid" }),
  }));
  const bar = { depth: depth(gx, 0, 20), svg: S(k.slabOf({ x: gx - 0.9, y: -HALF + 1, w: 1.8, d: HALF * 2 - 2, r: 0.6 }, 19, 1.6, P, 2), { tone: "hi" }) };
  return [...posts, bar];
}

function gauge() {
  // a small dial counting the follower's blocked seconds, on a stand beside the entry
  const x = -32, y = BACK < 0 ? 18 : -18, z = 16;
  const out = [];
  out.push(S(k.slabOf({ x: x - 5, y: y - 5, w: 10, d: 10, r: 1.5 }, 0, 3, P, 3, 0.4), { tone: "mid" }));
  out.push(S(k.cylinder(x, y, 1.4, 3, z - 3, P, 16), { tone: "mid" }));
  out.push(S(k.cylinder(x, y, 9, z, 3, P, 48, 0.6), { tone: "hi", crease: "lo" }));
  out.push(L(k.ring(x, y, 7.6, z + 3, P, 48), { tone: "lo" }));
  const t = k.radialTicks(x, y, 7, 30, 5, z + 3, [1, 2], P);
  out.push(L(t.minor, { tone: "lo" }), L(t.major, { tone: "mid" }));
  const a = (12 / 30) * Math.PI * 2; // 12 of 30 seconds
  out.push(`<path class="iso-line" data-tone="lit" data-free="start" d="${k.lineOnTop([x, y], [x + Math.sin(a) * 6, y - Math.cos(a) * 6], z + 3.2, P)}" style="stroke-width:1"/>`);
  out.push(D([at([x, y, z + 3.2])], { size: 0.6 }));
  return { depth: depth(x, y), svg: out.join("") };
}

const FRONT = -BACK;
const slotX = (i) => i * BAY + BAY / 2;
const lane = [
  ...gate(),
  gauge(),
  { depth: depth(slotX(2), 0), svg: picker(slotX(2), 0, { lit: true, reach: BACK }) },
  { depth: depth(slotX(1), 0), svg: picker(slotX(1), 0, { tone: "hi" }) },
  { depth: depth(-22, 0), svg: picker(-22, 0, { tone: "hi" }) },
];

const label =
  "A cutaway pick aisle on a bench plate. One picker is stopped at a lit face in slot s02; the picker behind waits in s01 because the lane is single file; a third is held at the entry gate. A dial at the entry reads 12 of 30 seconds blocked.";
const body = [plate(), rack(BACK, RACK_TOP), laneFloor(), ...byDepth(lane).map((p) => p.svg), rack(FRONT, CUT)];

for (const theme of ["dark", "light"]) {
  const svg = cardSvg({
    theme,
    fig: "Fig 1",
    title: "Single-file aisle",
    hint: "one-way lane · one picker per slot",
    readout: "s02 picking 12.0 s · s01 blocked 12.0 s",
    label,
    width: WIDTH,
    height: HEIGHT,
    body,
  });
  writeFileSync(join(HERE, `aisle-${theme}.svg`), svg);
  console.log(`wrote aisle-${theme}.svg (${(svg.length / 1024).toFixed(0)} KB)`);
}
