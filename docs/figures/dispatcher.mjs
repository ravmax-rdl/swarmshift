// Fig 2: the response-threshold dispatcher as a bank of spring scales, one per task class.
// Weights on a pan are the stimulus s (one disc per waiting task); the spring under it is
// the threshold θ (more turns, stiffer). The pan drops by P = s²/(s²+θ²) of its travel, and
// the deepest pan is the class offered to the free worker (spec §5.5, decision 3).
// Build: node docs/figures/dispatcher.mjs  → dispatcher-dark.svg and dispatcher-light.svg
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { cardSvg } from "./card.mjs";
import * as k from "./kit/iso-kit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const WIDTH = 640;
const HEIGHT = 360;

const CLASSES = [
  { name: "PICK", s: 8, theta: 6 },
  { name: "REPL", s: 12, theta: 6 },
  { name: "PUT", s: 3, theta: 8 },
  { name: "COUNT", s: 2, theta: 10 },
];
const P_OF = (s, theta) => (s * s) / (s * s + theta * theta);
for (const c of CLASSES) c.p = P_OF(c.s, c.theta);
const WINNER = CLASSES.reduce((best, c) => (c.p > best.p ? c : best));

const PITCH = 40;
const REST = 50; // pan height with no load
const TRAVEL = 30; // full drop at P = 1
const DISC = 1.4;
const PLATE = { x: -26, y: -24, w: PITCH * 3 + 52, d: 48, r: 8 };
const PLATE_H = 9;
const FOOT_H = 4;

const P = k.fitProjection(
  [...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0), [0, 0, REST + 22], [PITCH * 3, 0, REST + 22]],
  WIDTH,
  HEIGHT,
  { pad: 18, azimuth: 56 },
);
const depth = (x, y, z = 0) => k.depthOf([x, y, z], P);
const BACK = depth(0, -1) < depth(0, 1) ? -1 : 1;
const at = (pt) => k.iso(pt, P);
const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (pts, style) => k.dotsSvg(pts, style);
const path = (pts) => pts.map((p, i) => `${i ? "L" : "M"}${at(p).map((v) => v.toFixed(2)).join(" ")}`).join("");

// A vertical coil as two polylines: the half behind the axis and the half in front of it.
function verticalCoil(cx, cy, r, z0, z1, turns) {
  const back = [];
  const front = [];
  let run = [];
  let near = null;
  const steps = Math.round(turns * 20);
  for (let i = 0; i <= steps; i++) {
    const a = (i / steps) * turns * Math.PI * 2;
    const pt = [cx + r * Math.cos(a), cy + r * Math.sin(a), z0 + (z1 - z0) * (i / steps)];
    const isNear = depth(pt[0], pt[1], pt[2]) > depth(cx, cy, pt[2]);
    if (near !== null && isNear !== near) {
      (near ? front : back).push(path([...run, pt]));
      run = [];
    }
    run.push(pt);
    near = isNear;
  }
  (near ? front : back).push(path(run));
  return { back: back.join(""), front: front.join("") };
}

function plate() {
  const out = [`<path class="iso-halo" d="${k.haloOf(PLATE, -PLATE_H - FOOT_H, PLATE_H, P)}"/>`];
  for (const [x, y] of [...k.corners(PLATE, 16)].sort((a, b) => depth(a[0], a[1]) - depth(b[0], b[1]))) {
    out.push(S(k.cylinder(x, y, 5.6, -PLATE_H - FOOT_H, 1.6, P, 24), { tone: "lo" }));
    out.push(S(k.cylinder(x, y, 4.2, -PLATE_H - FOOT_H + 1.6, FOOT_H - 1.6, P, 24), { tone: "mid" }));
  }
  out.push(S(k.slabOf(PLATE, -PLATE_H, PLATE_H, P, 8, 1.4), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(PLATE, 4.5), 0, P), { tone: "lo" }));
  const screws = k.corners(PLATE, 8);
  out.push(L(screws.map(([x, y]) => k.ring(x, y, 2, 0, P, 16)).join(""), { tone: "lo" }));
  out.push(D(screws.map(([x, y]) => at([x, y, 0])), { size: 0.5 }));
  // a rail along the front edge that the worker token rides on
  const ry = BACK < 0 ? 15 : -18;
  out.push(S(k.slabOf({ x: -14, y: ry, w: PITCH * 3 + 28, d: 3, r: 0.8 }, 0, 1.6, P, 3, 0.3), { tone: "lo" }));
  return out.join("");
}

function column(c, i) {
  const x = i * PITCH;
  const y = 0;
  const win = c === WINNER;
  const pan = REST - c.p * TRAVEL;
  const out = [];
  const foot = { x: x - 12, y: y - 12, w: 24, d: 24, r: 2.5 };
  out.push(S(k.slabOf(foot, 0, 4, P, 4, 0.6), { tone: "mid" }));
  out.push(L(k.planOutline(k.insetPlan(foot, 2.6), 4, P, 3), { tone: "faint" }));
  out.push(D(k.corners(foot, 3).map(([px, py]) => at([px, py, 4])), { size: 0.45 }));
  // the ruler stands behind the scale: P from 0 (top) to 1 (bottom), a major tick every 0.25
  const ry = BACK < 0 ? y - 11 : y + 8;
  const rx = x + 8;
  out.push(S(k.slabOf({ x: rx, y: ry, w: 3, d: 3, r: 0.4 }, 4, REST + 8, P, 2, 0.2), { tone: "mid" }));
  const face = BACK < 0 ? ry + 3 : ry;
  const ticks = [];
  for (let t = 0; t <= 20; t++) {
    const z = REST - (t / 20) * TRAVEL;
    const len = t % 5 === 0 ? 3.6 : 1.8;
    ticks.push(path([[rx - len, face, z], [rx, face, z]]));
  }
  out.push(L(ticks.join(""), { tone: "lo" }));
  // spring (threshold) around the rod, pan and weights (stimulus) on top
  const turns = Math.round(c.theta);
  const spring = verticalCoil(x, y, 5.2, 4, pan, turns);
  out.push(L(spring.back, { tone: "lo" }));
  out.push(S(k.cylinder(x, y, 1.2, 4, pan, P, 16), { tone: "mid", crease: "none" }));
  out.push(L(spring.front, { tone: win ? "hi" : "mid" }));
  out.push(S(k.cylinder(x, y, 9, pan, 2, P, 48, 0.5), win ? { tone: "hi", lit: true } : { tone: "mid" }));
  out.push(L(k.ring(x, y, 7.4, pan + 2, P, 40), { tone: "faint" }));
  for (let d = 0; d < c.s; d++) {
    const z = pan + 2 + d * DISC;
    out.push(S(k.cylinder(x, y, 6.2, z, DISC - 0.15, P, 40, 0.2), { tone: d % 2 ? "mid" : "hi" }));
  }
  // pointer from the pan rim to the ruler, reading P
  const arm = { x: x + 3, y: (BACK < 0 ? ry + 1 : ry + 1), w: rx - x - 3 + 1.5, d: 1.2, r: 0.4 };
  out.push(S(k.slabOf(arm, pan + 0.6, 0.9, P, 2), win ? { tone: "hi", lit: true } : { tone: "hi" }));
  return { depth: depth(x, y), svg: out.join("") };
}

function worker() {
  // the free worker (W07) on the rail, stopped under the winning scale
  const x = CLASSES.indexOf(WINNER) * PITCH;
  const y = BACK < 0 ? 16.5 : -16.5;
  const out = [`<path class="iso-halo" d="${k.haloOf({ x: x - 5, y: y - 5, w: 10, d: 10, r: 5 }, 1.6, 0.1, P)}" style="filter:blur(2px)"/>`];
  out.push(S(k.cylinder(x, y, 4.6, 1.6, 1.4, P, 28), { tone: "lo" }));
  out.push(S(k.cylinder(x, y, 3.2, 3, 12, P, 28, 0.6), { tone: "hi" }));
  out.push(S(k.cylinder(x, y, 2.5, 15.4, 4.4, P, 24, 0.8), { tone: "hi" }));
  return { depth: depth(x, y), svg: out.join("") };
}

const label = `Four spring scales, one per task class. Weight discs are waiting tasks (stimulus s); springs are thresholds θ. Each pan drops by P = s²/(s²+θ²): ${CLASSES.map((c) => `${c.name.toLowerCase()} s ${c.s}, θ ${c.theta}, P ${c.p.toFixed(2)}`).join("; ")}. The deepest pan, ${WINNER.name.toLowerCase()}, is offered to the free worker.`;
const items = [...CLASSES.map(column), worker()].sort((a, b) => a.depth - b.depth);
const body = [plate(), ...items.map((it) => it.svg)];
const runnerUp = CLASSES.filter((c) => c !== WINNER).reduce((b, c) => (c.p > b.p ? c : b));

for (const theme of ["dark", "light"]) {
  const svg = cardSvg({
    theme,
    fig: "Fig 2",
    title: "Response-threshold dispatcher",
    hint: "weights = waiting tasks (s) · spring = threshold (θ)",
    readout: `W07 → ${WINNER.name.toLowerCase()} · P ${WINNER.p.toFixed(2)} (next ${runnerUp.name.toLowerCase()} ${runnerUp.p.toFixed(2)})`,
    label,
    width: WIDTH,
    height: HEIGHT,
    body,
  });
  writeFileSync(join(HERE, `dispatcher-${theme}.svg`), svg);
  console.log(`wrote dispatcher-${theme}.svg (${(svg.length / 1024).toFixed(0)} KB)`);
}
