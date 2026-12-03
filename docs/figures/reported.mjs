// Fig 4: two pictures of the floor. On the bench is the floor as it really is; behind it stands a
// plotting table, the picture every policy decides from (spec §5.4). A peg on the table sits where
// its picker last scanned; a picker whose check-in scan was missed isn't counted in the aisle; a
// task reaches the card rail only at the next WMS export tick, every 5 minutes (observe/wms.py).
// Build: node docs/figures/reported.mjs [--audit] [--check <dir>]
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { bench, G, k, writeCards } from "./bench.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const WIDTH = 640;
const HEIGHT = 360;

// ---- the model ----
const EXPORT_S = 300; // wms_export_interval_s in data/assumptions.yaml
const visibleAt = (s) => Math.ceil(Math.round((s / EXPORT_S) * 1e9) / 1e9) * EXPORT_S; // observe/wms.py
const hms = (s) => `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`;
const NOW = 10 * 3600 + 3 * 60 + 20; // 10:03:20
const TASKS = [
  { id: "T38", created: 9 * 3600 + 51 * 60 },
  { id: "T39", created: 9 * 3600 + 56 * 60 + 40 },
  { id: "T40", created: 9 * 3600 + 58 * 60 + 5 },
  { id: "T41", created: 10 * 3600 + 2 * 60 + 10 },
];
for (const t of TASKS) t.visible = visibleAt(t.created) <= NOW;
const WAITING = TASKS.filter((t) => !t.visible);

const BAY = 20;
const BAYS = 3;
const LANE_END = BAY * BAYS;
const RACK_D = 10;
const LANE_W = 20;
const ROWS = [0, 1, 2].map((i) => i * (RACK_D + LANE_W));
const AISLES = [
  { id: "A01", y0: RACK_D, entry: true },
  { id: "A02", y0: RACK_D * 2 + LANE_W, entry: false },
];
for (const a of AISLES) (a.y1 = a.y0 + LANE_W), (a.mid = a.y0 + LANE_W / 2);
const DEPOT = { x: LANE_END + 5, y: 12, w: 24, d: 46, r: 2 };
const bayX = (i) => i * BAY + BAY / 2;
// where each picker really is, and where its last scan put it
const PICKERS = [
  { id: "W03", truth: { aisle: "A01", bay: 0 }, scan: { aisle: "A01", bay: 0 } },
  { id: "W14", truth: { aisle: "A01", bay: 2 }, scan: { depot: [8, 12] }, missed: "check-in" },
  { id: "W07", truth: { aisle: "A02", bay: 2 }, scan: { aisle: "A02", bay: 0 } },
  { id: "W11", truth: { depot: [15, 30] }, scan: { depot: [15, 30] } },
];
const aisleOf = (id) => AISLES.find((a) => a.id === id);
const placeOf = (p) => (p.depot ? [DEPOT.x + p.depot[0], DEPOT.y + p.depot[1]] : [bayX(p.bay), aisleOf(p.aisle).mid]);
const inAisle = (where, id) => PICKERS.filter((p) => p[where].aisle === id).length;
const A01 = { truth: inAisle("truth", "A01"), seen: inAisle("scan", "A01") };
const stale = PICKERS.find((p) => p.id === "W07");
const baysBehind = Math.abs(stale.truth.bay - stale.scan.bay);

// ---- the world ----
const PLATE = { x: -12, y: -96, w: LANE_END + 50, d: 182, r: 9 };
const PLATE_H = 10;
const FOOT_H = 4;
const DECK_Z = 5;
const RACK_TOP = 12;
const TZ = 24; // plotting table top
const TOP = { x: 2, y: -88, w: 100, d: 72, r: 2.4 };
const SCALE = 0.7;
const PLAN0 = [TOP.x + 5, TOP.y + 5];
const plan = (x, y) => [PLAN0[0] + SCALE * x, PLAN0[1] + SCALE * y];
const INLAY_Z = TZ + 0.4;

const P = k.fitProjection(
  [...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0), ...k.boxCorners(TOP, TZ, TZ + 8)],
  WIDTH,
  HEIGHT,
  { pad: 12, azimuth: 38, elevation: 34 },
);
const B = bench(P);
const { at, L, D, box, cyl, ball, path3 } = B;

B.plate(PLATE, PLATE_H, FOOT_H);

// ---- the floor as it is ----
function chevron(x, y, dir, z, size = 1) {
  const s = dir * size;
  const pts = [[x - 2.4 * s, y - 4 * size], [x + 1.6 * s, y], [x - 2.4 * s, y + 4 * size], [x - 0.8 * s, y + 4 * size], [x + 3.2 * s, y], [x - 0.8 * s, y - 4 * size]];
  return k.onTop(pts, z, P, true);
}
for (const a of AISLES) {
  for (let i = 0; i < BAYS; i++) {
    const slot = { x: i * BAY + 1.2, y: a.y0 + 1.4, w: BAY - 2.4, d: LANE_W - 2.8, r: 1.2 };
    let extra = L(k.planOutline(k.insetPlan(slot, 2), 0.8, P, 3), { tone: "faint" });
    if (i === BAYS - 1) {
      extra += L(chevron(slot.x + 4.4, a.mid, a.entry ? -1 : 1, 0.8, 0.9), { tone: "lo" });
      extra += k.faceTextSvg(k.topMatrix([slot.x + slot.w - 1.1, a.mid + 4.6], 0.8, P, "y"), a.id, { size: 3, tone: "mid" });
    }
    box(`floor.${a.id}.${i}`, [slot.x, slot.y, 0], [slot.x + slot.w, slot.y + slot.d, 0.8], { tone: "lo", crease: "none" }, { r: 1.2, extra });
  }
}
ROWS.forEach((y0, r) => B.rack(r, y0, { bays: BAYS, bay: BAY, depth: RACK_D, deckZ: DECK_Z, top: RACK_TOP }));
// a check-in reader on the end post at each aisle mouth: occupancy is whatever these have scanned
for (const a of AISLES) {
  const y1 = a.y0;
  const r0 = { x0: LANE_END, x1: LANE_END + 1.8, y0: y1 - 2.2, y1: y1 + 0.3, z0: 7.2, z1: 10.6 };
  box(`reader.${a.id}`, [r0.x0, r0.y0, r0.z0], [r0.x1, r0.y1, r0.z1], { tone: "mid" }, {
    r: 0.3, steps: 2, bevel: 0.2,
    extra: L(B.faceX(r0.x1, r0.y0 + 0.5, r0.y1 - 0.5, r0.z0 + 1.4, r0.z1 - 0.5), { tone: "lo" }) + D([at([r0.x1, r0.y0 + 1.1, r0.z0 + 0.7])], { size: 0.4, tone: "hi" }),
  });
}
// the depot: a pad where lists start, with a scan station on it
box("depot.pad", [DEPOT.x, DEPOT.y, 0], [DEPOT.x + DEPOT.w, DEPOT.y + DEPOT.d, 0.6], { tone: "lo", crease: "none" }, {
  r: 2, extra: L(k.planOutline(k.insetPlan(DEPOT, 1.8), 0.6, P, 3), { tone: "faint" }),
});
{
  const sx = DEPOT.x + DEPOT.w - 6;
  const sy = DEPOT.y + 4;
  cyl("depot.station.foot", sx, sy, 3, 0.6, 0.8, { tone: "lo" }, { bevel: 0.2 });
  box("depot.station.post", [sx - 1.1, sy - 1.1, 1.4], [sx + 1.1, sy + 1.1, 13], { tone: "mid" }, { r: 0.3, steps: 2 });
  const head = { x0: sx - 3.4, y0: sy - 2.6, x1: sx + 2.2, y1: sy + 2.6 };
  box("depot.station.head", [head.x0, head.y0, 13], [head.x1, head.y1, 16.4], { tone: "mid" }, {
    r: 0.5, steps: 2, bevel: 0.3,
    extra: L(k.planOutline({ x: head.x0 + 1, y: head.y0 + 1, w: head.x1 - head.x0 - 2, d: head.y1 - head.y0 - 2, r: 0.4 }, 16.4, P, 2), { tone: "lo" }) + D([at([head.x1, sy + 1.6, 14.6])], { size: 0.55, tone: "hi" }),
  });
}
for (const p of PICKERS) {
  const [x, y] = placeOf(p.truth);
  const a = p.truth.aisle && aisleOf(p.truth.aisle);
  const dir = a ? (a.entry ? [-1, 0] : [1, 0]) : [-1, 0];
  const offset = a ? (a.entry ? 0 : -10) : 4; // the person stands behind the trolley
  B.picker(p.id, x + offset, y, a ? 0.8 : 0.6, dir, { tone: "hi" });
}
B.ruler("floor.ruler", { x: 0, y: PLATE.y + PLATE.d - 11, w: LANE_END, d: 6, r: 1 }, BAY / 5, 5);
B.labelPlate("floor.label", { x: DEPOT.x + 2, y: PLATE.y + PLATE.d - 15, w: 20, d: 10, r: 1.2 });

// ---- the plotting table: what every policy decides from ----
const LEG = 1.3;
const legs = [[TOP.x + 4, TOP.y + 4], [TOP.x + TOP.w - 4, TOP.y + 4], [TOP.x + 4, TOP.y + TOP.d - 4], [TOP.x + TOP.w - 4, TOP.y + TOP.d - 4]];
legs.forEach(([x, y], i) => {
  cyl(`table.pad${i}`, x, y, 2.2, 0, 0.7, { tone: "lo" }, { bevel: 0.2 });
  box(`table.leg${i}`, [x - LEG, y - LEG, 0.7], [x + LEG, y + LEG, TZ - 2], { tone: "mid" }, { r: 0.3, steps: 2 });
});
for (const [z0, z1, tag] of [[TZ - 5, TZ - 2, "apron"], [5, 6.4, "rail"]]) {
  const [a, b, c, d] = legs;
  box(`table.${tag}.back`, [a[0] + LEG, a[1] - LEG + 0.3, z0], [b[0] - LEG, a[1] + LEG - 0.3, z1], { tone: "mid" }, { r: 0.2, steps: 2 });
  box(`table.${tag}.front`, [c[0] + LEG, c[1] - LEG + 0.3, z0], [d[0] - LEG, c[1] + LEG - 0.3, z1], { tone: "mid" }, { r: 0.2, steps: 2 });
  box(`table.${tag}.left`, [a[0] - LEG + 0.3, a[1] + LEG, z0], [a[0] + LEG - 0.3, c[1] - LEG, z1], { tone: "mid" }, { r: 0.2, steps: 2 });
  box(`table.${tag}.right`, [b[0] - LEG + 0.3, b[1] + LEG, z0], [b[0] + LEG - 0.3, d[1] - LEG, z1], { tone: "mid" }, { r: 0.2, steps: 2 });
}
box("table.top", [TOP.x, TOP.y, TZ - 2], [TOP.x + TOP.w, TOP.y + TOP.d, TZ], { tone: "mid" }, {
  r: TOP.r, steps: 6, bevel: 0.6, inner: L(k.sideSeam(TOP, TZ - 1, P, 6), { tone: "faint" }),
});
// the plan inlay: the same floor at half scale
{
  const [x0, y0] = plan(-2, -2);
  const [x1, y1] = plan(DEPOT.x + DEPOT.w + 2, ROWS[2] + RACK_D + 2);
  let extra = "";
  for (const a of AISLES) {
    for (let i = 0; i < BAYS; i++) {
      const [sx, sy] = plan(i * BAY + 1.2, a.y0 + 1.4);
      extra += L(k.planOutline({ x: sx, y: sy, w: SCALE * (BAY - 2.4), d: SCALE * (LANE_W - 2.8), r: 0.6 }, TZ + 0.4, P, 3), { tone: "faint" });
    }
    const [cx, cy] = plan(LANE_END - 9, a.mid);
    extra += L(chevron(cx, cy, a.entry ? -1 : 1, TZ + 0.4, 0.6), { tone: "lo" });
    extra += k.faceTextSvg(k.topMatrix(plan(LANE_END - 1.6, a.mid + 5.2), TZ + 0.4, P, "y"), a.id, { size: 3 * SCALE * 1.3, tone: "mid" });
  }
  const [dx, dy] = plan(DEPOT.x, DEPOT.y);
  extra += L(k.planOutline({ x: dx, y: dy, w: SCALE * DEPOT.w, d: SCALE * DEPOT.d, r: 1 }, TZ + 0.4, P, 3), { tone: "lo" });
  box("table.inlay", [x0, y0, TZ], [x1, y1, TZ + 0.4], { tone: "lo", crease: "none" }, { r: 1, steps: 3, extra });
  ROWS.forEach((ry, r) => {
    const [a0, b0] = plan(0, ry);
    const [a1, b1] = plan(LANE_END, ry + RACK_D);
    const ticks = [];
    for (let i = 1; i < BAYS; i++) ticks.push(k.lineOnTop(plan(i * BAY, ry), plan(i * BAY, ry + RACK_D), TZ + 1.2, P));
    box(`table.row${r}`, [a0, b0, TZ + 0.4], [a1, b1, TZ + 1.2], { tone: "mid" }, { r: 0.4, steps: 2, extra: L(ticks.join(""), { tone: "faint" }) });
  });
}
// pegs: one per picker, standing where its last scan put it
for (const p of PICKERS) {
  const [x, y] = plan(...placeOf(p.scan));
  const lit = Boolean(p.missed); // counted nowhere it really is
  cyl(`peg.${p.id}.base`, x, y, 1.9, INLAY_Z, 0.6, { tone: "lo" }, { steps: 24, bevel: 0.2 });
  cyl(`peg.${p.id}.stem`, x, y, 0.6, INLAY_Z + 0.6, 4.4, { tone: lit ? "hi" : "mid" }, { steps: 16 });
  ball(`peg.${p.id}.head`, [x, y, INLAY_Z + 5 + 1.8], 1.8, { tone: lit ? "hi" : "mid", lit });
}
// the card rail along the near edge: every task the last export brought in
{
  const ry0 = TOP.y + TOP.d - 10;
  const ry1 = TOP.y + TOP.d - 4;
  const rx0 = PLAN0[0];
  const rx1 = PLAN0[0] + 52;
  box("rail.floor", [rx0, ry0, TZ], [rx1, ry1, TZ + 0.4], { tone: "lo" }, { r: 0.5, steps: 2 });
  box("rail.back", [rx0, ry0, TZ + 0.4], [rx1, ry0 + 0.8, TZ + 2], { tone: "mid" }, { r: 0.2, steps: 2 });
  box("rail.front", [rx0, ry1 - 0.8, TZ + 0.4], [rx1, ry1, TZ + 1.6], { tone: "mid" }, { r: 0.2, steps: 2, extra: D([at([rx0 + 1.4, ry1, TZ + 1]), at([rx1 - 1.4, ry1, TZ + 1])], { size: 0.35 }) });
  const cy = (ry0 + ry1) / 2;
  TASKS.filter((t) => t.visible).forEach((t, i) => {
    const cx0 = rx0 + 3 + i * 9;
    const rules = [0.7, 0.45, 0.6].map((share, n) => path3([[cx0 + 0.9, cy + 0.25, TZ + 5.6 - n * 1.3], [cx0 + 0.9 + 5 * share, cy + 0.25, TZ + 5.6 - n * 1.3]])).join("");
    box(`card.${t.id}`, [cx0, cy - 0.25, TZ + 0.4], [cx0 + 6.8, cy + 0.25, TZ + 7], { tone: "hi", crease: "lo" }, { r: 0.1, steps: 2, extra: L(rules, { tone: "lo", free: true }) });
  });
}
// the export clock and the hopper that holds a task until the next tick
{
  const cx = TOP.x + TOP.w - 12;
  const cy = TOP.y + 13;
  const R = 6.6;
  const z0 = TZ;
  const top = TZ + 2.2;
  const minute = ((NOW % 3600) / 60) / 60;
  const hour = ((NOW / 3600) % 12) / 12;
  const hand = (share, length, w, tone, free = "start") => {
    const a = share * Math.PI * 2;
    return `<path class="iso-line" data-tone="${tone}" data-free="${free}" d="${k.lineOnTop([cx - Math.sin(a) * 1.2, cy + Math.cos(a) * 1.2], [cx + Math.sin(a) * length, cy - Math.cos(a) * length], top + 0.05, P)}" style="stroke-width:${w}"/>`;
  };
  const ticks = k.radialTicks(cx, cy, R - 1, 60, 5, top, [0.5, 1.2], P);
  const next = visibleAt(NOW) % 3600 / 60 / 60;
  const na = next * Math.PI * 2;
  const nextMark = k.lineOnTop([cx + Math.sin(na) * (R - 3.2), cy - Math.cos(na) * (R - 3.2)], [cx + Math.sin(na) * (R - 1), cy - Math.cos(na) * (R - 1)], top, P);
  cyl("clock.body", cx, cy, R, z0, top - z0, { tone: "hi", crease: "lo" }, {
    steps: 56, bevel: 0.3, inner: L(k.knurl(cx, cy, R, z0, top, 84, P, 0.3), { tone: "faint" }),
    extra: L(k.ring(cx, cy, R - 1, top, P, 56), { tone: "lo" }) + L(ticks.minor, { tone: "lo" }) + L(ticks.major, { tone: "mid" }) + `<path class="iso-line" data-tone="hi" d="${nextMark}" style="stroke-width:1.3"/>` + hand(hour, R - 3.6, 1.1, "hi") + hand(minute, R - 1.8, 0.8, "hi") + L(k.ring(cx, cy, 0.6, top, P, 12), { tone: "mid" }),
  });
  // hopper: a tray with a closed flap on its front, the waiting card inside
  const h = { x0: TOP.x + TOP.w - 21, x1: TOP.x + TOP.w - 4, y0: TOP.y + 30, y1: TOP.y + 44 };
  box("hopper.floor", [h.x0, h.y0, TZ], [h.x1, h.y1, TZ + 0.4], { tone: "lo" }, { r: 0.4, steps: 2 });
  box("hopper.back", [h.x0, h.y0, TZ + 0.4], [h.x1, h.y0 + 0.8, TZ + 3.4], { tone: "mid" }, { r: 0.2, steps: 2 });
  box("hopper.left", [h.x0, h.y0 + 0.8, TZ + 0.4], [h.x0 + 0.8, h.y1, TZ + 3.4], { tone: "mid" }, { r: 0.2, steps: 2 });
  box("hopper.right", [h.x1 - 0.8, h.y0 + 0.8, TZ + 0.4], [h.x1, h.y1, TZ + 3.4], { tone: "mid" }, { r: 0.2, steps: 2 });
  WAITING.forEach((t, i) => {
    const c = { x0: h.x0 + 2, x1: h.x1 - 2, y0: h.y0 + 2 + i * 0.4, y1: h.y1 - 2.2 };
    const rules = [0.7, 0.45, 0.6].map((share, n) => k.lineOnTop([c.x0 + 1, c.y0 + 1.6 + n * 2.2], [c.x0 + 1 + (c.x1 - c.x0 - 2) * share, c.y0 + 1.6 + n * 2.2], TZ + 0.7, P)).join("");
    box(`card.${t.id}`, [c.x0, c.y0, TZ + 0.4], [c.x1, c.y1, TZ + 0.7], { tone: "hi", crease: "lo" }, { r: 0.2, steps: 2, extra: L(rules, { tone: "lo", free: true }) });
  });
  const flapZ1 = TZ + 2.8;
  box("hopper.flap", [h.x0 + 0.8, h.y1 - 0.7, TZ + 0.4], [h.x1 - 0.8, h.y1, flapZ1], { tone: "mid" }, { r: 0.2, steps: 2 });
  const F = G.frameAlong([h.x0 + 0.8, h.y1 - 0.35, flapZ1], [1, 0, 0]);
  B.disc("hopper.hinge", F, 0, h.x1 - h.x0 - 1.6, 0.45, { tone: "hi" }, { steps: 12 });
}

// ---- the scan feed: every scan reaches the table by this cable, and nothing else moves a peg ----
{
  const sx = DEPOT.x + DEPOT.w - 6;
  const sy = DEPOT.y + 4;
  const portZ = 5.2;
  B.disc("feed.port", G.frameAlong([sx, sy - 1.1, portZ], [0, -1, 0]), 0, 0.8, 1.3, { tone: "mid" }, { bevel: 0.2 });
  const [lx, ly] = [TOP.x + TOP.w - 4, TOP.y + TOP.d - 4];
  const jb = { x0: lx - 2.2, x1: lx + 2.2, y0: ly + LEG, y1: ly + LEG + 3.8, z0: 13, z1: 18.4 };
  const jbPlan = { x: jb.x0, y: jb.y0, w: jb.x1 - jb.x0, d: jb.y1 - jb.y0, r: 0.4 };
  box("feed.box", [jb.x0, jb.y0, jb.z0], [jb.x1, jb.y1, jb.z1], { tone: "mid" }, {
    r: 0.4, steps: 2, bevel: 0.3, inner: L(k.sideSeam(jbPlan, jb.z1 - 1.2, P, 2), { tone: "faint" }),
    extra: D([at([jb.x0 + 0.8, jb.y1, jb.z1 - 2.2]), at([jb.x1 - 0.8, jb.y1, jb.z1 - 2.2]), at([jb.x0 + 0.8, jb.y1, jb.z0 + 0.8]), at([jb.x1 - 0.8, jb.y1, jb.z0 + 0.8])], { size: 0.35 }),
  });
  const cy = (jb.y0 + jb.y1) / 2;
  const Z = 1.0; // lying just off the bench
  B.cable("feed.cable", [[sx, sy - 1.9, portZ], [sx, sy - 5.6, portZ], [sx, sy - 5.6, Z], [sx, -8, Z], [lx, -8, Z], [lx, cy, Z], [lx, cy, jb.z0]], 0.6, { tone: "mid", bend: 3 });
}

const { body, audit } = B.finish();

const label = `A bench floor model and, behind it, the plotting table that every policy decides from. The table shows the same two aisles at half scale, with a peg where each picker last scanned. W14 has walked into A01, but its check-in scan was missed, so its peg is still at the depot and A01 reads ${A01.seen} of ${A01.truth}. W07 is about to leave A02; its last scan was ${baysBehind} bays back, and so is its peg. The export clock reads ${hms(NOW)}; task ${WAITING.map((t) => t.id).join(", ")}, created at ${WAITING.map((t) => hms(t.created)).join(", ")}, waits in the hopper until the ${hms(visibleAt(NOW))} export puts it on the rail.`;

writeCards({
  here: HERE,
  base: "reported",
  fig: "Fig 4",
  title: "What the policies see",
  hint: "bench = the floor · table = what policies read",
  readout: `${hms(NOW)} · A01 seen ${A01.seen} of ${A01.truth} · ${WAITING[0].id} shows at ${hms(visibleAt(WAITING[0].created))}`,
  label,
  width: WIDTH,
  height: HEIGHT,
  body,
});
audit();
