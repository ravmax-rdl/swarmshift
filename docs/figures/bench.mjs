// Shared builders for the recorded figures (Fig 3 on). Every part is drawn with the kit and
// recorded with its true shape, so kit/audit.mjs can settle the painter's order from geometry
// and prove that every part rests on another one. Figs 1 and 2 predate this and sort by hand.
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { cardSvg } from "./card.mjs";
import * as A from "./kit/audit.mjs";
import * as k from "./kit/iso-kit.mjs";
import * as G from "./kit/lathe.mjs";
import { tubePieces, tubeSvg } from "./kit/tube.mjs";

export { A, G, k };

export function bench(P) {
  const R = A.recorder(P);
  const KS = G.scaleOf(P);
  const at = (p) => k.iso(p, P);
  const S = (paths, style) => k.solidSvg(paths, style);
  const L = (d, style) => k.lineSvg(d, style);
  const D = (points, style) => k.dotsSvg(points, style);
  const path3 = (points, closed = false) => k.pathOf(points.map(at), closed);
  const back = [];

  const put = (name, ref, svg, shapes = [], { bias = 0, ...rest } = {}) => R.put({ name, at: ref, bias, svg, shapes, ...rest });

  // An axis-aligned rounded box from corner to corner.
  function box(name, [x0, y0, z0], [x1, y1, z1], style = {}, { r = 0.4, steps = 3, bevel = 0, extra = "", inner = "", bias = 0, meta = {} } = {}) {
    const plan = { x: Math.min(x0, x1), y: Math.min(y0, y1), w: Math.abs(x1 - x0), d: Math.abs(y1 - y0), r };
    const h = z1 - z0;
    const shape = R.solid(A.slab(plan, z0, h, { name, ...meta }, steps));
    put(name, [plan.x + plan.w / 2, plan.y + plan.d / 2, z0 + h / 2], S(k.slabOf(plan, z0, h, P, steps, bevel), { tone: "mid", ...style, inner }) + extra, [shape], { bias });
    return { plan, z0, z1, shape };
  }

  // A vertical cylinder standing at (cx, cy) from z to z + h.
  function cyl(name, cx, cy, r, z, h, style = {}, { steps = 28, bevel = 0, extra = "", inner = "", bias = 0, meta = {} } = {}) {
    const shape = R.solid(A.cylinder(cx, cy, r, z, h, { name, ...meta }));
    put(name, [cx, cy, z + h / 2], S(k.cylinder(cx, cy, r, z, h, P, steps, bevel), { tone: "mid", ...style, inner }) + extra, [shape], { bias });
    return shape;
  }

  // A disc on any axis: frame F, from s0 to s1 along F.a.
  function disc(name, F, s0, s1, r, style = {}, { steps, bevel = 0, extra = "", inner = "", bias = 0, meta = {} } = {}) {
    const shape = R.solid(A.disc(F, s0, s1, r, { name, ...meta }));
    const paths = G.disc(s0, s1, r, F, P, { bevel, ...(steps ? { steps } : {}) });
    put(name, G.add3(F.o, G.mul3(F.a, (s0 + s1) / 2)), S(paths, { tone: "mid", ...style, inner }) + extra, [shape], { bias });
    return shape;
  }

  // A turned part from a half-section [[s, r], ...] on frame F.
  function turned(name, F, profile, style = {}, { extra = "", inner = "", bias = 0, smooth, steps, rims, bevel = 0, meta = {} } = {}) {
    const options = { bevel, ...(smooth !== undefined ? { smooth } : {}), ...(steps ? { steps } : {}), ...(rims ? { rims } : {}) };
    const paths = G.solidOf(profile, F, P, options);
    const mid = (profile[0][0] + profile[profile.length - 1][0]) / 2;
    const shape = R.solid(A.solid(F, profile, { name, ...meta }));
    put(name, G.add3(F.o, G.mul3(F.a, mid)), S(paths, { tone: "mid", ...style, inner }) + extra, [shape], { bias });
    return shape;
  }

  function ball(name, c, r, style = {}, { bias = 0, extra = "", meta = {} } = {}) {
    const shape = R.solid(A.ball(c, r, { name, ...meta }));
    put(name, c, S(G.sphereOf(c, r, P, { steps: 32 }), { tone: "mid", ...style }) + extra, [shape], { bias });
    return shape;
  }

  // A closed outline on a vertical face at x = const (spanning y0..y1, z0..z1).
  const faceX = (x, y0, y1, z0, z1) => path3([[x, y0, z0], [x, y1, z0], [x, y1, z1], [x, y0, z1]], true);
  const faceY = (y, x0, x1, z0, z1) => path3([[x0, y, z0], [x1, y, z0], [x1, y, z1], [x0, y, z1]], true);

  // The bench plate: halo, four feet, a bevelled slab with a seam, groove and corner screws.
  function plate(PLATE, PLATE_H, FOOT_H) {
    back.push(`<path class="iso-halo" d="${k.haloOf(PLATE, -PLATE_H - FOOT_H, PLATE_H, P)}"/>`);
    const byDepth = (pts) => [...pts].sort((a, b) => k.depthOf([a[0], a[1], 0], P) - k.depthOf([b[0], b[1], 0], P));
    for (const [x, y] of byDepth(k.corners(PLATE, 20))) {
      back.push(S(k.cylinder(x, y, 6.4, -PLATE_H - FOOT_H, 1.6, P, 28), { tone: "lo" }));
      back.push(S(k.cylinder(x, y, 5, -PLATE_H - FOOT_H + 1.6, FOOT_H - 1.6, P, 28), { tone: "mid" }));
    }
    back.push(S(k.slabOf(PLATE, -PLATE_H, PLATE_H, P, 8, 1.6), { tone: "mid", inner: L(k.sideSeam(PLATE, -PLATE_H / 2, P, 8), { tone: "faint" }) }));
    back.push(L(k.planOutline(k.insetPlan(PLATE, 5), 0, P), { tone: "lo" }));
    const screws = k.corners(PLATE, 10);
    back.push(L(screws.map(([x, y]) => k.ring(x, y, 2.2, 0, P, 16)).join(""), { tone: "lo" }));
    back.push(D(screws.map(([x, y]) => at([x, y, 0])), { size: 0.5 }));
    R.solid(A.slab(PLATE, -PLATE_H, PLATE_H, { name: "stand.plate", ground: true }, 8));
  }

  // A ruler strip with ticks hanging from its far edge, and two screws.
  function ruler(name, strip, step, every) {
    const ticks = k.topTicks(strip.x + 3, strip.x + strip.w - 3, step, every, strip.y, 0.6, [1.1, 1.9], P);
    const screws = D([at([strip.x + 1.6, strip.y + strip.d / 2, 0.6]), at([strip.x + strip.w - 1.6, strip.y + strip.d / 2, 0.6])], { size: 0.42 });
    box(name, [strip.x, strip.y, 0], [strip.x + strip.w, strip.y + strip.d, 0.6], { tone: "lo", crease: "none" }, { r: 1, extra: L(ticks.minor, { tone: "lo" }) + L(ticks.major, { tone: "mid" }) + screws });
  }

  // A label plate: inset outline, three rule lines that stand for printed text, two screws.
  function labelPlate(name, plan) {
    const lines = [0.7, 0.5, 0.6].map((share, i) => k.lineOnTop([plan.x + 3, plan.y + 3.2 + i * 2.6], [plan.x + 3 + (plan.w - 8) * share, plan.y + 3.2 + i * 2.6], 0.8, P)).join("");
    const extra = L(k.planOutline(k.insetPlan(plan, 1.3), 0.8, P, 3), { tone: "faint" }) + L(lines, { tone: "lo", free: true }) + D([at([plan.x + plan.w - 2.4, plan.y + 2.4, 0.8]), at([plan.x + plan.w - 2.4, plan.y + plan.d - 2.4, 0.8])], { size: 0.42 });
    box(name, [plan.x, plan.y, 0], [plan.x + plan.w, plan.y + plan.d, 0.8], { tone: "lo", crease: "none" }, { r: 1.2, extra });
  }

  // A picker: a turned token with a head, pushing a trolley with a tote along `dir` ([±1, 0] or [0, ±1]).
  function picker(id, x, y, z, dir, { tone = "hi", lit = false, tote = true } = {}) {
    const along = dir;
    const across = [-dir[1], dir[0]];
    const w = (a, c) => [x + along[0] * a + across[0] * c, y + along[1] * a + across[1] * c];
    const rect = (name, a0, a1, c0, c1, z0, z1, style, options) => {
      const [p, q] = [w(a0, c0), w(a1, c1)];
      return box(name, [Math.min(p[0], q[0]), Math.min(p[1], q[1]), z0], [Math.max(p[0], q[0]), Math.max(p[1], q[1]), z1], style, options);
    };
    const F = G.frameOf([x, y, z], [0, 0, 1], [1, 0, 0], [0, 1, 0]);
    cyl(`${id}.foot`, x, y, 3.1, z, 1.1, { tone: "lo" }, { steps: 32, bevel: 0.3 });
    // a waisted body: r(s) = 2 + 0.6·((s − 5.8) / 4.7)², sampled smooth and shaded from its true slope
    const radius = (s) => 2 + 0.6 * ((s - 5.8) / 4.7) ** 2;
    const slope = (s) => (1.2 * (s - 5.8)) / 4.7 ** 2;
    const body = Array.from({ length: 22 }, (_, i) => {
      const s = 1.1 + (8.5 * i) / 21;
      return [s, radius(s), i > 0 && i < 21 ? 1 : 0].slice(0, i > 0 && i < 21 ? 3 : 2);
    });
    turned(`${id}.body`, F, body, { tone, lit, crease: "lo" }, { smooth: { slope }, inner: L(G.arcOf(F, 5.8, radius(5.8), P, { slope: 0 }), { tone: "faint" }) });
    cyl(`${id}.collar`, x, y, 1.6, z + 9.6, 0.8, { tone: "mid" }, { steps: 20 });
    ball(`${id}.head`, [x, y, z + 10.4 + 2.15], 2.15, { tone, lit });
    if (!tote) return;
    const Z = z;
    for (const [a, c] of [[5.4, -2.3], [5.4, 2.3], [12.2, -2.3], [12.2, 2.3]]) {
      const [cx, cy] = w(a, c);
      cyl(`${id}.caster${a}${c}`, cx, cy, 0.75, Z, 1.5, { tone: "lo" }, { steps: 14 });
    }
    rect(`${id}.deck`, 4.4, 13.2, -3.1, 3.1, Z + 1.5, Z + 2.2, { tone: "lo" }, { r: 0.6 });
    const crate = rect(`${id}.tote`, 5.8, 12.8, -2.8, 2.8, Z + 2.2, Z + 6.4, { tone: "mid" }, { r: 0.6, bevel: 0.3 });
    // the tote's open top: a rim outline inset on the lid
    R.items[R.items.length - 1].svg += L(k.planOutline(k.insetPlan(crate.plan, 0.7), Z + 6.4, P, 3), { tone: "faint" });
    rect(`${id}.post-l`, 4.4, 5.2, -2.9, -2.1, Z + 2.2, Z + 10.2, { tone: "mid" }, { r: 0.3 });
    rect(`${id}.post-r`, 4.4, 5.2, 2.1, 2.9, Z + 2.2, Z + 10.2, { tone: "mid" }, { r: 0.3 });
    rect(`${id}.bar`, 4.4, 5.2, -3.1, 3.1, Z + 10.2, Z + 10.9, { tone: "hi" }, { r: 0.3 });
  }

  // A double-sided rack row along x from 0 to bays·bay: posts on foot plates, beams, wire decks,
  // cartons, pallets on the floor level, an end frame toward +x. Cut at `top`, like a section model.
  // With `cut`, the row is cut away near the floor, as in a cutaway model: only the foot plates and
  // post stubs stay, each stub's cut face hatched, so the lane behind it is in plain view.
  function rack(r, y0, { bays = 3, bay = 22, depth = 12, deckZ = 6, top = 13, post = 1.6, cut = null } = {}) {
    const end = bays * bay;
    const postSpan = (i) => (i === 0 ? [0, post] : i === bays ? [end - post, end] : [i * bay - post / 2, i * bay + post / 2]);
    const faces = [[y0, y0 + post], [y0 + depth - post, y0 + depth]];
    if (cut != null) {
      for (let i = 0; i <= bays; i++) {
        const [x0, x1] = postSpan(i);
        for (const [ya, yb] of faces) {
          box(`rack${r}.foot${i}.${ya}`, [x0 - 0.4, ya - (ya === y0 ? 0 : 0.4), 0], [x1 + 0.4, yb + (ya === y0 ? 0.4 : 0), 0.4], { tone: "lo" }, { r: 0.2, steps: 2 });
          const hatch = [0.3, 0.7].map((t) => k.lineOnTop([x0 + (x1 - x0) * t, ya + 0.15], [x0 + 0.15, ya + (yb - ya) * t], cut, P)).join("");
          box(`rack${r}.stub${i}.${ya}`, [x0, ya, 0.4], [x1, yb, cut], { tone: "mid" }, { r: 0.2, steps: 2, extra: L(hatch, { tone: "lo", free: true }) });
        }
      }
      return;
    }
    for (let i = 0; i <= bays; i++) {
      const [x0, x1] = postSpan(i);
      for (const [ya, yb] of faces) {
        const fy = ya === y0 ? yb + 0.1 : ya - 0.1;
        box(`rack${r}.foot${i}.${ya}`, [x0 - 0.4, ya - (ya === y0 ? 0 : 0.4), 0], [x1 + 0.4, yb + (ya === y0 ? 0.4 : 0), 0.4], { tone: "lo" }, { r: 0.2, steps: 2, extra: D([at([(x0 + x1) / 2, fy, 0.4])], { size: 0.3, tone: "mid" }) });
        const holes = [];
        for (let z = 2; z < top - 1; z += 1.6) holes.push(at([x1, (ya + yb) / 2, z]));
        box(`rack${r}.post${i}.${ya}`, [x0, ya, 0.4], [x1, yb, top], { tone: "mid" }, { r: 0.2, steps: 2, extra: D(holes, { size: 0.28, tone: "lo" }) });
      }
    }
    for (let i = 0; i < bays; i++) {
      const xa = postSpan(i)[1];
      const xb = postSpan(i + 1)[0];
      for (const [ya, yb] of faces) box(`rack${r}.beam${i}.${ya}`, [xa, ya + 0.2, deckZ - 1.4], [xb, yb - 0.2, deckZ], { tone: "mid" }, { r: 0.2, steps: 2 });
      const deck = { x: xa, y: y0 + 0.4, w: xb - xa, d: depth - 0.8, r: 0.3 };
      const wires = [];
      for (let x = xa + 2.4; x < xb - 1; x += 2.4) wires.push(k.lineOnTop([x, deck.y], [x, deck.y + deck.d], deckZ + 0.4, P));
      box(`rack${r}.deck${i}`, [deck.x, deck.y, deckZ], [deck.x + deck.w, deck.y + deck.d, deckZ + 0.4], { tone: "lo" }, { r: 0.3, steps: 2, extra: L(wires.join(""), { tone: "faint" }) });
      // cartons on the deck: one or two per bay, varied but fixed
      const seed = (r * 7 + i * 3) % 5;
      // a pallet on the floor level of every other bay, with fork pockets and a carton on it
      if ((r + i) % 2 === 0) {
        const pa = { x0: xa + 1.2, x1: xb - 1.2, y0: y0 + 2.4, y1: y0 + depth - 2.4 };
        const pockets = [0.25, 0.65].map((t) => faceX(pa.x1, pa.y0 + (pa.y1 - pa.y0) * t, pa.y0 + (pa.y1 - pa.y0) * (t + 0.1), 0.2, 0.7)).join("");
        box(`rack${r}.pallet${i}`, [pa.x0, pa.y0, 0], [pa.x1, pa.y1, 1.1], { tone: "lo" }, { r: 0.2, steps: 2, extra: L(pockets, { tone: "faint" }) });
        const cx1 = pa.x1 - 1.6 - (seed % 2) * 3;
        const loadTop = 4.2;
        box(`rack${r}.load${i}`, [pa.x0 + 1, pa.y0 + 0.6, 1.1], [cx1, pa.y1 - 0.6, loadTop], { tone: "mid" }, { r: 0.4, steps: 2, bevel: 0.2, extra: L(k.lineOnTop([pa.x0 + 1, (pa.y0 + pa.y1) / 2], [cx1, (pa.y0 + pa.y1) / 2], loadTop, P), { tone: "faint" }) });
      }
      const cartons = seed < 2 ? [[2.2, 9.4]] : seed < 4 ? [[1.8, 8.6], [10.2, 18.4]] : [[3.2, 17.6]];
      cartons.forEach(([c0, c1], n) => {
        const h = [5.2, 4.2, 6][(seed + n) % 3];
        const x0 = xa + c0;
        const x1 = Math.min(xb - 0.6, xa + c1);
        const yA = y0 + 1.6;
        const yB = y0 + depth - 1.6;
        const tape = k.lineOnTop([x0, (yA + yB) / 2], [x1, (yA + yB) / 2], deckZ + 0.4 + h, P);
        const tag = L(faceX(x1, yA + 1.4, yA + 4.6, deckZ + 1.4, deckZ + 3.4), { tone: "faint" });
        box(`rack${r}.carton${i}.${n}`, [x0, yA, deckZ + 0.4], [x1, yB, deckZ + 0.4 + h], { tone: "mid" }, { r: 0.4, steps: 2, bevel: 0.3, extra: L(tape, { tone: "faint" }) + tag });
      });
    }
    // end frame at the cross-aisle: two horizontal braces between the end posts
    const [ex0, ex1] = postSpan(bays);
    for (const z of [2.4, 9.2]) box(`rack${r}.brace${z}`, [ex0 + 0.4, y0 + post, z], [ex1 - 0.4, y0 + depth - post, z + 0.6], { tone: "mid" }, { r: 0.2, steps: 2 });
  }

  // A cable along a route of straight legs, filleted, cut into depth-sorted chunks and recorded
  // for the audit. Each end finishes on a connector shell (on a port) or a terminal dot.
  const CABLES = [];
  function cable(name, points, r = 0.6, { tone = "mid", bend = 3, shells = [true, true], maxLength = 14, bias = 0.05 } = {}) {
    const route = G.fillet(points, Math.max(bend, r * 2.6), 10, { P, tube: r });
    const total = G.pathLength(route);
    const SHELL = Math.max(1.6, r * 2.4);
    const gaps = [...(shells[0] ? [[0, SHELL]] : []), ...(shells[1] ? [[total - SHELL, total]] : [])];
    R.route(name, route, r, { gaps, limp: true, rims: shells.map((on) => (on ? r * 1.9 : r)) });
    CABLES.push(name);
    tubePieces(route, r, P, { maxLength, spacing: Math.max(0.6, Math.min(1.6, r)), gaps }).forEach((piece, index) =>
      put(`${name}:${index}`, piece.mid, tubeSvg(piece, { tone }), [A.tube(piece.points, piece.radii)], { bias, route: name, chunk: index }),
    );
    [0, 1].forEach((index) => {
      const end = index ? route[route.length - 1] : route[0];
      const tangent = G.tangentAlong(route, index ? total : 0);
      if (shells[index]) {
        const F = G.frameAlong(end, tangent);
        const [s0, s1] = index ? [-SHELL, 0] : [0, SHELL];
        const shape = R.solid(A.disc(F, s0, s1, r * 1.9, { name: `${name}.shell${index}`, owner: name }));
        put(`${name}.shell${index}`, G.add3(end, G.mul3(tangent, (s0 + s1) / 2)), S(G.disc(s0, s1, r * 1.9, F, P, { steps: 20, bevel: 0.2 }), { tone: "mid" }), [shape], { bias: bias + 0.1 });
      }
    });
    return route;
  }

  // Settle the order from geometry, then paint back to front.
  function finish({ allow = [], crowd = [], cover = [] } = {}) {
    A.settle(R, P);
    R.items.sort((a, b) => a.key - b.key);
    return { body: [...back, ...R.items.map((item) => item.svg)], audit: () => A.auditOrExit(R, P, { allow, crowd, cover }) };
  }

  return { R, KS, at, S, L, D, path3, back, put, box, cyl, disc, turned, ball, faceX, faceY, plate, ruler, labelPlate, picker, rack, cable, CABLES, finish };
}

// Write the two card SVGs, and with --check <dir> a plain page per theme for the line check.
export function writeCards({ here, base, fig, title, hint, readout, label, width, height, body }) {
  for (const theme of ["dark", "light"]) {
    const svg = cardSvg({ theme, fig, title, hint, readout, label, width, height, body });
    writeFileSync(join(here, `${base}-${theme}.svg`), svg);
    console.log(`wrote ${base}-${theme}.svg (${(svg.length / 1024).toFixed(0)} KB)`);
  }
  const at = process.argv.indexOf("--check");
  if (at > 0) {
    const dir = process.argv[at + 1];
    for (const theme of ["dark", "light"]) {
      const figure = k.figureSvg({ width, height, label, body });
      const page = k.pageHtml({ title, theme, body: k.plateHtml({ fig, title, hint, readout, keys: [], caption: "", body: `<div class="iso-stage">${figure}</div>` }), script: "" });
      writeFileSync(join(dir, `${base}-${theme}.html`), page);
    }
    console.log(`wrote check pages to ${dir}`);
  }
}
