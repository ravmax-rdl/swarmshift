// Fig 3: the soft aisle cap. Three aisle ends meet the front cross-aisle. Odd aisles are entered
// from the front and even ones leave by it (S-shape routing, spec §5.2), so A03 and A05 have entry
// gates and A04 has an exit. Each gate's dial counts the pickers checked in to its aisle (observed
// occupancy, spec §5.4); at k* the boom drops. W12's next aisle is A03, which is at the cap, so its
// list is re-sequenced and it heads for A05 first (spec §5.5, aisle controller).
// Build: node docs/figures/aisle-cap.mjs [--audit] [--check <dir>]
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { bench, G, k, writeCards } from "./bench.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const WIDTH = 640;
const HEIGHT = 360;

// ---- the model: every number on the card comes from here ----
const K_STAR = 3; // the cap; tuned per run, 3 in this drawing
const BAY = 22;
const BAYS = 3;
const LANE_END = BAY * BAYS; // x where the aisles meet the cross-aisle
const RACK_D = 12;
const LANE_W = 22;
// rows of racks and the lanes between them, from the back (low y) to the front
const ROWS = [0, 1, 2, 3].map((i) => i * (RACK_D + LANE_W));
const AISLES = [
  { id: "A03", y0: RACK_D, entry: true, pickers: [{ id: "W03", slot: 0 }, { id: "W09", slot: 1 }, { id: "W17", slot: 2 }] },
  { id: "A04", y0: RACK_D * 2 + LANE_W, entry: false, pickers: [{ id: "W21", slot: 4 }] },
  { id: "A05", y0: RACK_D * 3 + LANE_W * 2, entry: true, pickers: [{ id: "W06", slot: 1 }] },
];
for (const a of AISLES) {
  a.y1 = a.y0 + LANE_W;
  a.mid = a.y0 + LANE_W / 2;
  a.count = a.pickers.length; // every one of them scanned in at the gate
  a.closed = a.entry && a.count >= K_STAR; // closes at k*, reopens at k* - 1
}
const NEXT = ["A03", "A05", "A07"]; // W12's list before the gate
const full = (id) => AISLES.find((a) => a.id === id)?.closed;
const RESEQUENCED = [...NEXT.filter((id) => !full(id)), ...NEXT.filter(full)];
const W12 = { x: LANE_END + 23, y: 27 };

// ---- the world ----
const PLATE = { x: -14, y: -16, w: LANE_END + 46, d: 150, r: 9 };
const PLATE_H = 10;
const FOOT_H = 4;
const DECK_Z = 6; // the racks' first beam level
const RACK_TOP = 13; // the racks are cut here, like a section model
const HUB_Z = 13;
const GATE = { x0: LANE_END + 1.4, x1: LANE_END + 13.4, top: 18 };
const HUB_X = GATE.x1;
const BOOM_X = [HUB_X + 1.4, HUB_X + 3.6];

const P = k.fitProjection(
  [...k.boxCorners(PLATE, -PLATE_H - FOOT_H, 0), [HUB_X, ROWS[3] + 2, HUB_Z + 34], [GATE.x1, ROWS[1], GATE.top + 3]],
  WIDTH,
  HEIGHT,
  { pad: 14, azimuth: 22, elevation: 33 },
);
const B = bench(P);
const { at, L, D, box, cyl, disc, ball, path3 } = B;

B.plate(PLATE, PLATE_H, FOOT_H);

// ---- floor: slot plates in each lane, the cross-aisle walkway, ruler and label plate ----
function chevron(x, y, dir, z) {
  const s = dir; // +1 points to +x, -1 to -x
  const pts = [[x - 2.4 * s, y - 4], [x + 1.6 * s, y], [x - 2.4 * s, y + 4], [x - 0.8 * s, y + 4], [x + 3.2 * s, y], [x - 0.8 * s, y - 4]];
  return k.onTop(pts, z, P, true);
}
for (const a of AISLES) {
  for (let i = 0; i < BAYS; i++) {
    const slot = { x: i * BAY + 1.2, y: a.y0 + 1.6, w: BAY - 2.4, d: LANE_W - 3.2, r: 1.4 };
    let extra = L(k.planOutline(k.insetPlan(slot, 2.2), 0.8, P, 3), { tone: "faint" });
    if (i === BAYS - 1) extra += L(chevron(slot.x + 8, a.mid, a.entry ? -1 : 1, 0.8), { tone: "lo" });
    if (i === BAYS - 1) extra += k.faceTextSvg(k.topMatrix([slot.x + slot.w - 3.2, a.mid + 4.4], 0.8, P, "y"), a.id, { size: 3.4, tone: "mid" });
    box(`floor.${a.id}.${i}`, [slot.x, slot.y, 0], [slot.x + slot.w, slot.y + slot.d, 0.8], { tone: "lo", crease: "none" }, { r: 1.4, extra });
  }
  if (!a.entry) {
    // the exit's stop line, edge to edge of its slot plate
    const x = LANE_END - 4.6;
    B.R.items[B.R.items.length - 1].svg += L(k.lineOnTop([x, a.y0 + 1.6], [x, a.y1 - 1.6], 0.8, P), { tone: "mid" });
  }
}
const WALK = { x: LANE_END + 19, y: 2, w: 13, d: 114, r: 2 };
{
  let extra = L(k.planOutline(k.insetPlan(WALK, 2), 0.6, P, 3), { tone: "faint" });
  B.box("floor.walk", [WALK.x, WALK.y, 0], [WALK.x + WALK.w, WALK.y + WALK.d, 0.6], { tone: "lo", crease: "none" }, { r: 2, extra });
}
B.ruler("floor.ruler", { x: 0, y: PLATE.y + PLATE.d - 12, w: LANE_END, d: 6, r: 1 }, BAY / 5, 5);
B.labelPlate("floor.label", { x: WALK.x - 4, y: PLATE.y + 4, w: 20, d: 10, r: 1.2 });

// ---- racks ----
ROWS.forEach((y0, r) => B.rack(r, y0, { bays: BAYS, bay: BAY, depth: RACK_D, deckZ: DECK_Z, top: RACK_TOP }));

// ---- gates: a housing at the end of the rack row in front of the lane, a boom, a rest post ----
const ANGLE0 = -Math.PI * 0.75;
const SPAN = Math.PI * 1.5;
const DIAL_MAX = 6;
const angleOf = (n) => ANGLE0 + (n / DIAL_MAX) * SPAN;
function gate(a, rowY0, restY0) {
  const yh0 = rowY0 + 1.2;
  const yh1 = rowY0 + RACK_D - 1.2;
  const hubY = yh0 + 1.6;
  // base plate and housing
  const basePlan = { x: GATE.x0 - 0.8, y: rowY0 + 0.4, w: GATE.x1 - GATE.x0 + 1.6, d: RACK_D - 0.8, r: 0.8 };
  box(`gate.${a.id}.base`, [basePlan.x, basePlan.y, 0], [basePlan.x + basePlan.w, basePlan.y + basePlan.d, 1], { tone: "lo" }, { r: 0.8, bevel: 0.3, extra: D(k.corners(basePlan, 1.2).map(([x, y]) => at([x, y, 1])), { size: 0.4 }) });
  const house = { x: GATE.x0, y: yh0, w: GATE.x1 - GATE.x0, d: yh1 - yh0, r: 1 };
  const vents = [0, 1, 2].map((n) => B.faceX(GATE.x1, yh0 + 4.8, yh1 - 1.4, 2.6 + n * 1.5, 3.3 + n * 1.5)).join("");
  const sign = k.faceTextSvg(k.sideMatrix([GATE.x1, yh1 - 1.3], GATE.top - 0.9, P, "right"), a.id, { size: 1.9, tone: "mid" });
  box(`gate.${a.id}.house`, [house.x, house.y, 1], [house.x + house.w, house.y + house.d, GATE.top], { tone: "mid" }, {
    r: 1, steps: 4, bevel: 0.5, inner: L(k.sideSeam(house, GATE.top - 3, P, 4), { tone: "faint" }), extra: L(vents, { tone: "lo" }) + sign,
  });
  // check-in reader on the housing's front face, where a picker scans in before the lane
  const rx = GATE.x1 + 1;
  box(`gate.${a.id}.reader`, [GATE.x1, yh0 + 4.6, 6.4], [rx, yh1 - 1.2, 10.6], { tone: "mid" }, {
    r: 0.3, steps: 2, bevel: 0.2, extra: L(B.faceX(rx, yh0 + 5.4, yh1 - 3.4, 7.4, 9.8), { tone: "lo" }) + D([at([rx, yh1 - 2.2, 8.6])], { size: 0.55, tone: "hi" }),
  });
  // dial on the lid: count of pickers checked in, 0 to 6, with the cap marked
  const cx = (GATE.x0 + GATE.x1) / 2;
  const cy = (yh0 + yh1) / 2;
  const DR = 4.6;
  const top = GATE.top + 1.6;
  const ticks = k.radialTicks(cx, cy, DR - 0.9, DIAL_MAX * 2, 2, top, [0.6, 1.3], P, ANGLE0, SPAN);
  const capAt = angleOf(K_STAR);
  const capMark = k.lineOnTop([cx + Math.sin(capAt) * (DR - 2.6), cy - Math.cos(capAt) * (DR - 2.6)], [cx + Math.sin(capAt) * (DR - 0.9), cy - Math.cos(capAt) * (DR - 0.9)], top, P);
  const needleAt = angleOf(a.count);
  const needle = k.lineOnTop([cx - Math.sin(needleAt) * 0.9, cy + Math.cos(needleAt) * 0.9], [cx + Math.sin(needleAt) * (DR - 1.4), cy - Math.cos(needleAt) * (DR - 1.4)], top + 0.05, P);
  cyl(`gate.${a.id}.dial`, cx, cy, DR, GATE.top, 1.6, { tone: "hi", crease: "lo" }, {
    steps: 48, bevel: 0.3,
    inner: L(k.knurl(cx, cy, DR, GATE.top, top, 72, P, 0.3), { tone: "faint" }),
    extra: L(k.ring(cx, cy, DR - 0.9, top, P, 48), { tone: "lo" }) + L(ticks.minor, { tone: "lo" }) + L(ticks.major, { tone: "mid" }) + `<path class="iso-line" data-tone="hi" d="${capMark}" style="stroke-width:1.2"/>` + `<path class="iso-line" data-tone="hi" data-free="start" d="${needle}" style="stroke-width:0.9"/>` + L(k.ring(cx, cy, 0.7, top, P, 12), { tone: "mid" }),
  });
  // hub on the housing's front face, boom and counterweight
  const F = G.frameAlong([GATE.x1, hubY, HUB_Z], [1, 0, 0]);
  disc(`gate.${a.id}.hub`, F, 0, 1.4, 2.1, { tone: "mid" }, { bevel: 0.3 });
  const rest = { y0: restY0 + 4.4, y1: restY0 + 7.6 };
  if (a.closed) {
    const z0 = HUB_Z - 1.1;
    const z1 = HUB_Z + 1.1;
    const tip = rest.y0;
    const tail = hubY + 1.4;
    // red-and-white bands on a real boom; here, darker bands on the lit boom
    const bands = [];
    for (let y = tip + 2; y < tail - 4; y += 8) {
      const yb = Math.min(y + 4, tail - 4);
      bands.push(path3([[BOOM_X[0], y, z1], [BOOM_X[1], y, z1], [BOOM_X[1], yb, z1], [BOOM_X[0], yb, z1]], true));
      bands.push(path3([[BOOM_X[1], y, z1], [BOOM_X[1], yb, z1], [BOOM_X[1], yb, z0], [BOOM_X[1], y, z0]], true));
    }
    box(`gate.${a.id}.boom`, [BOOM_X[0], tip, z0], [BOOM_X[1], tail, z1], { tone: "hi", lit: true }, {
      r: 0.5, steps: 2, bevel: 0.3, extra: `<path class="iso-shade" data-shade="0" d="${bands.join("")}" style="opacity:.55"/>` + D([at([BOOM_X[1], hubY, HUB_Z])], { size: 0.7, tone: "lo" }),
    });
    box(`gate.${a.id}.weight`, [BOOM_X[0], tail, HUB_Z - 2], [BOOM_X[1] + 0.8, tail + 4, HUB_Z + 2], { tone: "mid" }, { r: 0.5, steps: 2, bevel: 0.3 });
  } else {
    const y0 = hubY - 1.1;
    const y1 = hubY + 1.1;
    const tail = HUB_Z - 1.4;
    const tip = HUB_Z + (hubY - rest.y0) - 2;
    const bands = [];
    for (let z = HUB_Z + 4; z < tip - 2; z += 8) {
      const zb = Math.min(z + 4, tip - 2);
      bands.push(path3([[BOOM_X[1], y0, z], [BOOM_X[1], y1, z], [BOOM_X[1], y1, zb], [BOOM_X[1], y0, zb]], true));
      bands.push(path3([[BOOM_X[0], y1, z], [BOOM_X[1], y1, z], [BOOM_X[1], y1, zb], [BOOM_X[0], y1, zb]], true));
    }
    box(`gate.${a.id}.boom`, [BOOM_X[0], y0, tail], [BOOM_X[1], y1, tip], { tone: "hi" }, {
      r: 0.5, steps: 2, bevel: 0.3, extra: `<path class="iso-shade" data-shade="0" d="${bands.join("")}" style="opacity:.55"/>` + D([at([BOOM_X[1], hubY, HUB_Z])], { size: 0.7, tone: "lo" }),
    });
    box(`gate.${a.id}.weight`, [BOOM_X[0], hubY - 2, tail - 4], [BOOM_X[1] + 0.8, hubY + 2, tail], { tone: "mid" }, { r: 0.5, steps: 2, bevel: 0.3 });
  }
  // rest post on the far side of the lane, at the next rack row's end
  const px = (BOOM_X[0] + BOOM_X[1]) / 2;
  const py = (rest.y0 + rest.y1) / 2;
  cyl(`gate.${a.id}.restfoot`, px, py, 2.6, 0, 0.8, { tone: "lo" }, { steps: 24, bevel: 0.2 });
  cyl(`gate.${a.id}.restpost`, px, py, 1.1, 0.8, HUB_Z - 1.1 - 1.4 - 0.8, { tone: "mid" }, { steps: 18, inner: L(k.sideArc(px, py, 1.1, 5, P, 12), { tone: "faint" }) });
  box(`gate.${a.id}.saddle`, [BOOM_X[0] - 0.9, rest.y0, HUB_Z - 1.1 - 1.4], [BOOM_X[1] + 0.9, rest.y1, HUB_Z - 1.1], { tone: "mid" }, { r: 0.3, steps: 2 });
  box(`gate.${a.id}.prong0`, [BOOM_X[0] - 0.9, rest.y0, HUB_Z - 1.1], [BOOM_X[0], rest.y1, HUB_Z + 1.6], { tone: "mid" }, { r: 0.2, steps: 2 });
  box(`gate.${a.id}.prong1`, [BOOM_X[1], rest.y0, HUB_Z - 1.1], [BOOM_X[1] + 0.9, rest.y1, HUB_Z + 1.6], { tone: "mid" }, { r: 0.2, steps: 2 });
}
gate(AISLES[0], ROWS[1], ROWS[0]);
gate(AISLES[2], ROWS[3], ROWS[2]);

// ---- the exit's safety mirror: a convex mirror on a post at the end of the A04 lane's far rack row ----
{
  // A04's near rack row is row 2; the mirror stands on its end, out of the boom's way
  const mx = LANE_END + 3.4;
  const y = ROWS[2] + RACK_D - 3.6;
  const POST_TOP = 22;
  cyl("mirror.foot", mx, y, 2.2, 0, 0.8, { tone: "lo" }, { steps: 20, bevel: 0.2 });
  cyl("mirror.post", mx, y, 0.8, 0.8, POST_TOP - 0.8, { tone: "mid" }, { steps: 16, inner: L(k.sideArc(mx, y, 0.8, 8, P, 10), { tone: "faint" }) });
  // an arm out toward the cross-aisle, a ball knuckle on its end, the mirror on the knuckle
  const kx = mx + 4.6;
  box("mirror.arm", [mx - 0.6, y - 0.6, POST_TOP], [kx, y + 0.6, POST_TOP + 1.2], { tone: "mid" }, { r: 0.3, steps: 2 });
  const knuckle = [kx, y, POST_TOP + 1.2 + 0.9];
  ball("mirror.knuckle", knuckle, 0.9, { tone: "mid" });
  const axis = G.unit3([0.5, 0.84, -0.18]);
  const F = G.frameAlong(G.add3(knuckle, G.mul3(axis, 0.9)), axis);
  disc("mirror.rim", F, 0, 1.2, 5.2, { tone: "mid" }, { bevel: 0.3 });
  const dome = [[1.2, 4.6]];
  for (let i = 1; i <= 16; i++) {
    const r = 4.6 * Math.cos((i / 16) * (Math.PI / 2));
    dome.push([1.2 + 1.5 * Math.sqrt(Math.max(0, 1 - (r / 4.6) ** 2)), r, 1]);
  }
  B.turned("mirror.glass", F, dome, { tone: "hi" });
}

// ---- pickers ----
for (const a of AISLES) {
  for (const p of a.pickers) {
    const dir = a.entry ? [-1, 0] : [1, 0];
    // a picker stands near the entry end of its slot; the trolley goes ahead in its direction
    const x = a.entry ? (BAYS - p.slot) * BAY - 4 : LANE_END - 22;
    B.picker(p.id, x, a.mid, 0.8, dir, { tone: "hi" });
  }
}
B.picker("W12", W12.x, W12.y, 0.6, [0, 1], { tone: "hi" });

const { body, audit } = B.finish();

const a3 = AISLES[0];
const a5 = AISLES[2];
const label = `Three aisle ends on a bench plate, cut low like a section model. A03 and A05 are entered from the front cross-aisle through boom gates; A04 leaves by it. Each gate's dial counts the pickers checked in to its aisle. A03 holds ${a3.count}, its cap k* is ${K_STAR}, so its boom is down. Picker W12, whose list went ${NEXT.join(", ")}, is re-sequenced to ${RESEQUENCED.join(", ")} and turns toward A05, which holds ${a5.count}.`;

writeCards({
  here: HERE,
  base: "aisle-cap",
  fig: "Fig 3",
  title: "Soft aisle cap",
  hint: `dial = pickers checked in · boom drops at k* = ${K_STAR}`,
  readout: `A03 ${a3.count}/${K_STAR} closed · W12 → ${RESEQUENCED[0]} (${a5.count}/${K_STAR}), A03 later`,
  label,
  width: WIDTH,
  height: HEIGHT,
  body,
});
audit();
