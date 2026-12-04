// Fig 5: the driver's check (spec §5.5). Time separation lets a truck into an aisle only when the
// aisle has no observed pickers. Here the gate's dial reads 0, but W14 is inside: its check-in scan
// was missed. The driver looks down the aisle before going in, as drivers do today, sees W14 and
// waits, and a safety_check event records the picker the data missed.
// Build: node docs/figures/driver-check.mjs [--audit] [--check <dir>]
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { bench, G, k, writeCards } from "./bench.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const WIDTH = 640;
const HEIGHT = 360;

// ---- the model ----
const K_STAR = 3;
const AISLE = { id: "A03", y0: 12, y1: 34 };
AISLE.mid = (AISLE.y0 + AISLE.y1) / 2;
const TRUCK = "R2";
const PICKERS = [{ id: "W14", checkedIn: false, x: 15, y: AISLE.y0 + 8 }];
const observed = PICKERS.filter((p) => p.checkedIn).length; // what the gate counts
const inside = PICKERS.length; // what the driver sees
const truckMayEnter = observed === 0; // time separation, on the observed state
const driverWaits = inside > 0; // the driver's check, on the true state
const safetyCheck = truckMayEnter && driverWaits ? { aisle: AISLE.id, truck: TRUCK, missed: PICKERS.filter((p) => !p.checkedIn).map((p) => p.id) } : null;

const BAY = 22;
const BAYS = 2;
const LANE_END = BAY * BAYS;
const RACK_D = 12;
const ROWS = [0, 34];
const DECK_Z = 6;
const RACK_TOP = 13;

// ---- the world ----
const PLATE = { x: -10, y: -10, w: 114, d: 62, r: 9 };
const PLATE_H = 10;
const FOOT_H = 4;
const YC = AISLE.mid;
const P = k.fitProjection(
  [...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0), ...k.boxCorners({ x: LANE_END, y: 12, w: 50, d: 24 }, 0, 35)],
  WIDTH,
  HEIGHT,
  { pad: 14, azimuth: 56, elevation: 35 },
);
const B = bench(P);
const { at, L, D, box, cyl, disc, ball, path3 } = B;

B.plate(PLATE, PLATE_H, FOOT_H);

// ---- floor: the lane's slot plates, the truck's stop bar at the mouth, ruler and label plate ----
function chevron(x, y, dir, z) {
  const s = dir;
  const pts = [[x - 2.4 * s, y - 4], [x + 1.6 * s, y], [x - 2.4 * s, y + 4], [x - 0.8 * s, y + 4], [x + 3.2 * s, y], [x - 0.8 * s, y - 4]];
  return k.onTop(pts, z, P, true);
}
for (let i = 0; i < BAYS; i++) {
  const slot = { x: i * BAY + 1.2, y: AISLE.y0 + 1.6, w: BAY - 2.4, d: AISLE.y1 - AISLE.y0 - 3.2, r: 1.4 };
  let extra = L(k.planOutline(k.insetPlan(slot, 2.2), 0.8, P, 3), { tone: "faint" });
  if (i === BAYS - 1) {
    extra += L(chevron(slot.x + 8, AISLE.mid, -1, 0.8), { tone: "lo" });
    extra += k.faceTextSvg(k.topMatrix([slot.x + slot.w - 3.2, AISLE.mid + 4.4], 0.8, P, "y"), AISLE.id, { size: 3.4, tone: "mid" });
  }
  box(`floor.${i}`, [slot.x, slot.y, 0], [slot.x + slot.w, slot.y + slot.d, 0.8], { tone: "lo", crease: "none" }, { r: 1.4, extra });
}
// the truck stop bar on the cross-aisle, clear of the gate
const STOP_X = LANE_END + 8;
box("floor.stop", [STOP_X, AISLE.y0 + 1.6, 0], [STOP_X + 1.4, AISLE.y1 - 1.6, 0.4], { tone: "mid" }, { r: 0.3, steps: 2 });
B.labelPlate("floor.label", { x: LANE_END + 30, y: PLATE.y + PLATE.d - 14, w: 20, d: 9, r: 1.2 });

// the near row is cut away at the floor so the lane is in view
ROWS.forEach((y0, r) => B.rack(r, y0, { bays: BAYS, bay: BAY, depth: RACK_D, deckZ: DECK_Z, top: RACK_TOP, cut: r === 1 ? 2.6 : null }));

// ---- the gate at the mouth: housing, check-in reader and the dial of pickers checked in ----
const GATE = { x0: LANE_END + 1.4, x1: LANE_END + 13.4, top: 18 };
const ANGLE0 = -Math.PI * 0.75;
const SPAN = Math.PI * 1.5;
const DIAL_MAX = 6;
const angleOf = (n) => ANGLE0 + (n / DIAL_MAX) * SPAN;
{
  const rowY0 = ROWS[1];
  const yh0 = rowY0 + 1.2;
  const yh1 = rowY0 + RACK_D - 1.2;
  const basePlan = { x: GATE.x0 - 0.8, y: rowY0 + 0.4, w: GATE.x1 - GATE.x0 + 1.6, d: RACK_D - 0.8, r: 0.8 };
  box("gate.base", [basePlan.x, basePlan.y, 0], [basePlan.x + basePlan.w, basePlan.y + basePlan.d, 1], { tone: "lo" }, { r: 0.8, bevel: 0.3, extra: D(k.corners(basePlan, 1.2).map(([x, y]) => at([x, y, 1])), { size: 0.4 }) });
  const house = { x: GATE.x0, y: yh0, w: GATE.x1 - GATE.x0, d: yh1 - yh0, r: 1 };
  const vents = [0, 1, 2].map((n) => B.faceX(GATE.x1, yh0 + 4.8, yh1 - 1.4, 2.6 + n * 1.5, 3.3 + n * 1.5)).join("");
  const sign = k.faceTextSvg(k.sideMatrix([GATE.x1, yh1 - 1.3], GATE.top - 0.9, P, "right"), AISLE.id, { size: 1.9, tone: "mid" });
  // the gate's state, engraved on the lane side of the lid band: held for a truck
  const state = k.faceTextSvg(k.sideMatrix([GATE.x0 + 1.6, yh1], GATE.top - 0.9, P, "left"), "TRUCK", { size: 1.9, tone: "mid" });
  box("gate.house", [house.x, house.y, 1], [house.x + house.w, house.y + house.d, GATE.top], { tone: "mid" }, {
    r: 1, steps: 4, bevel: 0.5, inner: L(k.sideSeam(house, GATE.top - 3, P, 4), { tone: "faint" }), extra: L(vents, { tone: "lo" }) + sign + state,
  });
  const rx = GATE.x1 + 1;
  box("gate.reader", [GATE.x1, yh0 + 4.6, 6.4], [rx, yh1 - 1.2, 10.6], { tone: "mid" }, {
    r: 0.3, steps: 2, bevel: 0.2, extra: L(B.faceX(rx, yh0 + 5.4, yh1 - 3.4, 7.4, 9.8), { tone: "lo" }) + D([at([rx, yh1 - 2.2, 8.6])], { size: 0.55, tone: "hi" }),
  });
  const cx = (GATE.x0 + GATE.x1) / 2;
  const cy = (yh0 + yh1) / 2;
  const DR = 4.6;
  const top = GATE.top + 1.6;
  const ticks = k.radialTicks(cx, cy, DR - 0.9, DIAL_MAX * 2, 2, top, [0.6, 1.3], P, ANGLE0, SPAN);
  const capAt = angleOf(K_STAR);
  const capMark = k.lineOnTop([cx + Math.sin(capAt) * (DR - 2.6), cy - Math.cos(capAt) * (DR - 2.6)], [cx + Math.sin(capAt) * (DR - 0.9), cy - Math.cos(capAt) * (DR - 0.9)], top, P);
  const needleAt = angleOf(observed);
  const needle = k.lineOnTop([cx - Math.sin(needleAt) * 0.9, cy + Math.cos(needleAt) * 0.9], [cx + Math.sin(needleAt) * (DR - 1.4), cy - Math.cos(needleAt) * (DR - 1.4)], top + 0.05, P);
  cyl("gate.dial", cx, cy, DR, GATE.top, 1.6, { tone: "hi", crease: "lo" }, {
    steps: 48, bevel: 0.3,
    inner: L(k.knurl(cx, cy, DR, GATE.top, top, 72, P, 0.3), { tone: "faint" }),
    extra: L(k.ring(cx, cy, DR - 0.9, top, P, 48), { tone: "lo" }) + L(ticks.minor, { tone: "lo" }) + L(ticks.major, { tone: "mid" }) + `<path class="iso-line" data-tone="hi" d="${capMark}" style="stroke-width:1.2"/>` + `<path class="iso-line" data-tone="hi" data-free="start" d="${needle}" style="stroke-width:0.9"/>` + L(k.ring(cx, cy, 0.7, top, P, 12), { tone: "mid" }),
  });
}

// ---- the reach truck, stopped behind the bar, forks toward the lane ----
// x runs from the fork tips (front) to the operator's platform (rear); y is across the truck
const TX = {
  tip: LANE_END + 10.6, // fork tips
  shank: LANE_END + 22, // forks turn up here
  carriage: LANE_END + 22.8,
  mast: LANE_END + 23.8,
  mastBack: LANE_END + 25.6,
  rear: LANE_END + 40.6, // back of the chassis
  end: LANE_END + 48.6, // back of the platform
};
const HALF = 7.2;
const LEG = [5.2, 7]; // baselegs, inner and outer edge from the centreline
// pallet, forks and load
{
  const p = { x0: TX.tip + 0.2, x1: TX.shank - 0.4 };
  for (const [y0, y1, n] of [[-4.6, -3.6, 0], [-0.5, 0.5, 1], [3.6, 4.6, 2]]) {
    box(`load.stringer${n}`, [p.x0, YC + y0, 2.4], [p.x1, YC + y1, 3.4], { tone: "lo" }, { r: 0.2, steps: 2 });
  }
  box("load.deck", [p.x0, YC - 4.6, 3.4], [p.x1, YC + 4.6, 3.9], { tone: "lo" }, { r: 0.2, steps: 2 });
  const xm = (p.x0 + p.x1) / 2;
  for (const [z0, z1, layer] of [[3.9, 7.5, 0], [7.5, 11.1, 1]]) {
    for (const [xa, xb] of [[p.x0 + 0.3, xm - 0.1], [xm + 0.1, p.x1 - 0.3]]) {
      for (const [ya, yb] of [[YC - 4.4, YC - 0.1], [YC + 0.1, YC + 4.4]]) {
        const tape = layer === 1 ? L(k.lineOnTop([xa, (ya + yb) / 2], [xb, (ya + yb) / 2], z1, P), { tone: "faint" }) : "";
        const tag = yb > YC + 1 ? L(B.faceY(yb, xb - 2.6, xb - 0.6, z0 + 0.8, z0 + 2.2), { tone: "faint" }) : "";
        box(`load.carton${layer}.${xa.toFixed(0)}.${ya.toFixed(0)}`, [xa, ya, z0], [xb, yb, z1], { tone: "mid" }, { r: 0.3, steps: 2, extra: tape + tag });
      }
    }
  }
  for (const s of [-1, 1]) {
    const [ya, yb] = s < 0 ? [YC - 3.1, YC - 1.7] : [YC + 1.7, YC + 3.1];
    box(`truck.tine${s}`, [TX.tip, ya, 2.6], [TX.shank, yb, 3.4], { tone: "mid" }, { r: 0.2, steps: 2 });
    box(`truck.shank${s}`, [TX.shank, ya, 2.6], [TX.carriage, yb, 9], { tone: "mid" }, { r: 0.2, steps: 2 });
  }
}
// carriage and load backrest
box("truck.carriage", [TX.carriage, YC - 5.2, 2.4], [TX.mast, YC + 5.2, 6], { tone: "mid" }, {
  r: 0.3, steps: 2, extra: L(B.faceY(YC + 5.2, TX.carriage + 0.2, TX.mast - 0.2, 3.2, 5.2), { tone: "faint" }),
});
for (const [y0, y1, n] of [[-5.2, -4.4, 0], [-1.9, -1.3, 1], [1.3, 1.9, 2], [4.4, 5.2, 3]]) {
  box(`truck.backrest${n}`, [TX.carriage, YC + y0, 6], [TX.carriage + 0.8, YC + y1, 12.2], { tone: "mid" }, { r: 0.2, steps: 2 });
}
box("truck.backrest.top", [TX.carriage, YC - 5.2, 12.2], [TX.carriage + 0.8, YC + 5.2, 13], { tone: "mid" }, { r: 0.2, steps: 2 });
// baselegs, with a load wheel under each tip
for (const s of [-1, 1]) {
  const [ya, yb] = s < 0 ? [YC - LEG[1], YC - LEG[0]] : [YC + LEG[0], YC + LEG[1]];
  box(`truck.leg${s}`, [TX.tip + 0.4, ya, 1.6], [TX.mastBack, yb, 3.2], { tone: "mid" }, { r: 0.5, steps: 3, bevel: 0.2 });
  const F = G.frameAlong([TX.tip + 2.2, ya + 0.2, 0.8], [0, 1, 0]);
  disc(`truck.loadwheel${s}`, F, 0, yb - ya - 0.4, 0.8, { tone: "lo" }, { steps: 16 });
}
// the mast: a base tie between the legs, outer and inner uprights, lift cylinder, top ties, sheaves
box("truck.mast.base", [TX.mast, YC - LEG[0], 1.8], [TX.mastBack, YC + LEG[0], 3.2], { tone: "mid" }, { r: 0.2, steps: 2 });
for (const s of [-1, 1]) {
  const outer = s < 0 ? [YC - LEG[1], YC - LEG[0]] : [YC + LEG[0], YC + LEG[1]];
  const inner = s < 0 ? [YC - LEG[0], YC - 4.2] : [YC + 4.2, YC + LEG[0]];
  const holes = [];
  for (let z = 5; z < 29; z += 2.2) holes.push(at([TX.mastBack, (outer[0] + outer[1]) / 2, z]));
  box(`truck.mast.outer${s}`, [TX.mast, outer[0], 3.2], [TX.mastBack, outer[1], 30], { tone: "mid" }, { r: 0.2, steps: 2, extra: D(holes, { size: 0.25, tone: "lo" }) });
  box(`truck.mast.inner${s}`, [TX.mast + 0.2, inner[0], 3.2], [TX.mastBack - 0.2, inner[1], 33.5], { tone: "mid" }, { r: 0.2, steps: 2 });
}
box("truck.mast.tie", [TX.mastBack, YC - LEG[1], 28.6], [TX.mastBack + 0.8, YC + LEG[1], 30], { tone: "mid" }, { r: 0.2, steps: 2 });
box("truck.mast.crown", [TX.mast + 0.2, YC - LEG[0], 33.5], [TX.mastBack - 0.2, YC + LEG[0], 34.7], { tone: "mid" }, { r: 0.2, steps: 2 });
{
  const cx = (TX.mast + TX.mastBack) / 2;
  cyl("truck.lift.barrel", cx, YC, 0.85, 3.2, 22.8, { tone: "mid" }, { steps: 18, inner: L(k.sideArc(cx, YC, 0.85, 24.6, P, 10), { tone: "faint" }) });
  cyl("truck.lift.rod", cx, YC, 0.4, 26, 7.5, { tone: "hi" }, { steps: 12 });
  for (const dy of [-2.6, 2.6]) {
    const F = G.frameAlong([cx, YC + dy - 0.4, 34.7 + 0.75], [0, 1, 0]);
    disc(`truck.sheave${dy}`, F, 0, 0.8, 0.75, { tone: "mid" }, { steps: 16 });
  }
}
// bumper, chassis with the battery hood, drive wheels
box("truck.bumper", [TX.mastBack, YC - HALF, 1.6], [TX.rear, YC + HALF, 3.2], { tone: "lo" }, { r: 1.4, steps: 4, bevel: 0.3 });
for (const s of [-1, 1]) {
  const y0 = s < 0 ? YC - HALF + 0.6 : YC + HALF - 2.2;
  const F = G.frameAlong([TX.rear - 4.6, y0, 0.8], [0, 1, 0]);
  disc(`truck.wheel${s}`, F, 0, 1.6, 0.8, { tone: "lo" }, { steps: 18 });
}
{
  const hood = { x: TX.mastBack + 1.6, y: YC - HALF + 1.4, w: TX.rear - TX.mastBack - 6.2, d: 2 * HALF - 2.8, r: 0.8 };
  const vents = [0, 1, 2, 3].map((n) => B.faceY(YC + HALF, TX.mastBack + 3 + n * 2.2, TX.mastBack + 4.4 + n * 2.2, 4.4, 7.6)).join("");
  const name = k.faceTextSvg(k.sideMatrix([TX.mastBack + 13.4, YC + HALF], 7.8, P, "left"), TRUCK, { size: 2.6, tone: "mid" });
  box("truck.chassis", [TX.mastBack, YC - HALF, 3.2], [TX.rear, YC + HALF, 9.4], { tone: "mid" }, {
    r: 1.4, steps: 4, bevel: 0.4,
    inner: L(k.sideSeam({ x: TX.mastBack, y: YC - HALF, w: TX.rear - TX.mastBack, d: 2 * HALF, r: 1.4 }, 8.4, P, 4), { tone: "faint" }),
    extra: L(k.planOutline(hood, 9.4, P, 3), { tone: "lo" }) + L(vents, { tone: "lo" }) + name + D(k.corners(hood, 0.9).map(([x, y]) => at([x, y, 9.4])), { size: 0.3 }),
  });
}
// the operator's platform at the back, with a side wall, a rear wall and its pad, two casters under
box("truck.platform", [TX.rear, YC - HALF, 1.0], [TX.end, YC + HALF, 1.8], { tone: "lo" }, {
  r: 0.6, steps: 3, extra: L([0, 1, 2, 3].map((n) => k.lineOnTop([TX.rear + 1.4 + n * 1.6, YC - HALF + 1], [TX.rear + 1.4 + n * 1.6, YC + HALF], 1.8, P)).join(""), { tone: "faint" }),
});
for (const s of [-1, 1]) cyl(`truck.caster${s}`, TX.end - 1.4, YC + s * (HALF - 1.4), 0.6, 0, 1.0, { tone: "lo" }, { steps: 12 });
box("truck.wall.side", [TX.rear, YC - HALF, 1.8], [TX.end, YC - HALF + 1, 10.4], { tone: "mid" }, { r: 0.3, steps: 2, bevel: 0.2 });
box("truck.wall.rear", [TX.end - 1, YC - HALF + 1, 1.8], [TX.end, YC + 1.2, 10.4], { tone: "mid" }, { r: 0.3, steps: 2, bevel: 0.2 });
box("truck.wall.pad", [TX.end - 1.2, YC - HALF + 1.2, 10.4], [TX.end + 0.2, YC + 1, 11.8], { tone: "lo" }, { r: 0.5, steps: 2, bevel: 0.3 });
// console on the chassis: steering knob, joystick, and the printer with the safety_check ticket
{
  const c = { x0: TX.rear - 3.6, x1: TX.rear - 0.2, y0: YC - HALF + 1.2, y1: YC - 0.8 };
  box("truck.console", [c.x0, c.y0, 9.4], [c.x1, c.y1, 12.2], { tone: "mid" }, {
    r: 0.4, steps: 2, bevel: 0.2, extra: L(B.faceX(c.x1, c.y0 + 0.8, c.y1 - 0.8, 10.2, 11.4), { tone: "lo" }),
  });
  cyl("truck.steer", c.x0 + 1.4, c.y0 + 1.8, 1.2, 12.2, 0.5, { tone: "mid" }, { steps: 18, bevel: 0.15 });
  cyl("truck.steer.spinner", c.x0 + 1.4 + 0.6, c.y0 + 1.8, 0.25, 12.7, 1.0, { tone: "hi" }, { steps: 10 });
  cyl("truck.stick", c.x0 + 1.6, c.y1 - 1.4, 0.25, 12.2, 2.2, { tone: "mid" }, { steps: 10 });
  ball("truck.stick.knob", [c.x0 + 1.6, c.y1 - 1.4, 14.4 + 0.6], 0.6, { tone: "hi" });
  const pr = { x0: TX.rear - 3.2, x1: TX.rear - 0.6, y0: YC + 0.4, y1: YC + 3.4 };
  box("truck.printer", [pr.x0, pr.y0, 9.4], [pr.x1, pr.y1, 11.4], { tone: "mid" }, {
    r: 0.3, steps: 2, bevel: 0.2, extra: D([at([pr.x1, pr.y0 + 0.7, 10.4])], { size: 0.35, tone: "hi" }),
  });
  const t = { x0: pr.x0 + 1.1, x1: pr.x0 + 1.4, y0: pr.y0 + 0.5, y1: pr.y1 - 0.5 };
  const rules = [0.8, 0.5, 0.65, 0.4].map((share, n) => path3([[t.x1, t.y1 - 0.3, 14.6 - n * 0.8], [t.x1, t.y1 - 0.3 - (t.y1 - t.y0 - 0.6) * share, 14.6 - n * 0.8]])).join("");
  box("truck.ticket", [t.x0, t.y0, 11.4], [t.x1, t.y1, 15.4], { tone: "hi", crease: "lo" }, { r: 0.05, steps: 1, extra: L(rules, { tone: "lo", free: true }) });
}
// overhead guard: three posts, a frame, slats across
{
  const posts = [
    [TX.mastBack + 0.8, TX.mastBack + 2, YC - HALF, YC - HALF + 1.2, 9.4],
    [TX.mastBack + 0.8, TX.mastBack + 2, YC + HALF - 1.2, YC + HALF, 9.4],
    [TX.end - 1, TX.end, YC - HALF, YC - HALF + 1, 10.4],
  ]; // the entry side at the back stays open, so the driver steps on from the cross-aisle
  const ROOF = 21;
  posts.forEach(([x0, x1, y0, y1, z0], n) => box(`truck.guard.post${n}`, [x0, y0, z0], [x1, y1, ROOF], { tone: "mid" }, { r: 0.3, steps: 2 }));
  box("truck.guard.rail0", [TX.mastBack + 0.8, YC - HALF, ROOF], [TX.end, YC - HALF + 1.2, ROOF + 1], { tone: "mid" }, { r: 0.3, steps: 2 });
  box("truck.guard.rail1", [TX.mastBack + 0.8, YC + HALF - 1.2, ROOF], [TX.end, YC + HALF, ROOF + 1], { tone: "mid" }, { r: 0.3, steps: 2 });
  box("truck.guard.front", [TX.mastBack + 0.8, YC - HALF + 1.2, ROOF], [TX.mastBack + 2, YC + HALF - 1.2, ROOF + 1], { tone: "mid" }, { r: 0.2, steps: 2 });
  box("truck.guard.back", [TX.end - 1.2, YC - HALF + 1.2, ROOF], [TX.end, YC + HALF - 1.2, ROOF + 1], { tone: "mid" }, { r: 0.2, steps: 2 });
  for (let n = 0, x = TX.mastBack + 3.6; x < TX.end - 2.6; n++, x += 2.9) {
    box(`truck.guard.slat${n}`, [x, YC - HALF + 1.2, ROOF + 0.2], [x + 0.9, YC + HALF - 1.2, ROOF + 0.8], { tone: "mid" }, { r: 0.15, steps: 2 });
  }
  cyl("truck.beacon.base", TX.end - 0.6, YC - HALF + 3.2, 0.8, ROOF + 1, 0.6, { tone: "mid" }, { steps: 14 });
  ball("truck.beacon", [TX.end - 0.6, YC - HALF + 3.2, ROOF + 1.6 + 0.7], 0.7, { tone: "hi" });
}

// ---- people: the driver on the platform, W14 at the far end of the lane ----
B.picker("driver", TX.rear + 3.6, YC - 0.4, 1.8, [-1, 0], { tone: "hi", tote: false });
for (const p of PICKERS) B.picker(p.id, p.x, p.y, 0.8, [-1, 0], { tone: "hi", lit: !p.checkedIn });

const { body, audit } = B.finish();

const label = `A reach truck, ${TRUCK}, waits behind the stop bar at the mouth of aisle ${AISLE.id} with a pallet on its forks. The dial on the gate counts the pickers checked in and reads ${observed}, so time separation would let the truck in, and the gate is held for it. But ${PICKERS.map((p) => p.id).join(", ")} is picking at the far end of the lane; its check-in scan was missed. The driver looks down the aisle before going in, sees the picker and waits. The ticket on the console is the safety_check event that records the picker the data missed.`;

writeCards({
  here: HERE,
  base: "driver-check",
  fig: "Fig 5",
  title: "The driver's check",
  hint: "dial = pickers checked in · driver looks first",
  readout: `${AISLE.id} reads ${observed} · ${safetyCheck.missed.join(", ")} inside · ${TRUCK} waits`,
  label,
  width: WIDTH,
  height: HEIGHT,
  body,
});
audit();
