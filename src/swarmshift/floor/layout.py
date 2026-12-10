"""Warehouse floor geometry: aisles as single-file lanes, plus a free-flow open graph.

Aisle k (0-based) sits at x = k * pitch. Its slots run from the front end (y = 0) to the
back end (y = (bays + 1) * bay_width). Even aisles are entered at the front, odd aisles at
the back (one-way, alternating: S-shape routing). Lane slots are never part of the open
graph; movers reach an aisle's entry through the cross-aisles and the side corridors.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

NodeKind = Literal["slot", "end", "corridor", "depot"]


class LayoutSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    aisles: int = Field(ge=1)
    bays_per_side: int = Field(ge=1)
    levels: int = Field(ge=1)
    bay_width_m: float = Field(gt=0)
    aisle_pitch_m: float = Field(gt=0)


@dataclass(frozen=True)
class Node:
    id: str
    x_m: float
    y_m: float
    kind: NodeKind


@dataclass(frozen=True)
class Aisle:
    id: str
    index: int
    entry: str
    exit: str
    slots: list[str]  # in travel order, entry side first


@dataclass(frozen=True)
class Face:
    sku: str
    aisle: str
    slot: str
    side: Literal["L", "R"]
    level: int


@dataclass
class Layout:
    name: str
    bay_width_m: float
    nodes: dict[str, Node]
    aisles: list[Aisle]
    faces: dict[str, Face]
    _adjacent: dict[str, list[tuple[str, float]]] = field(default_factory=dict, repr=False)

    def aisle(self, aisle_id: str) -> Aisle:
        for a in self.aisles:
            if a.id == aisle_id:
                return a
        raise KeyError(aisle_id)

    def distance_m(self, a: str, b: str) -> float:
        na, nb = self.nodes[a], self.nodes[b]
        return math.hypot(na.x_m - nb.x_m, na.y_m - nb.y_m)

    def path_length_m(self, path: list[str]) -> float:
        return sum(self.distance_m(a, b) for a, b in zip(path, path[1:], strict=False))

    def shortest_open_path(self, a: str, b: str) -> list[str]:
        """Dijkstra over the open graph; ties are broken by node id for determinism."""
        if a == b:
            return [a]
        best: dict[str, float] = {a: 0.0}
        prev: dict[str, str] = {}
        heap: list[tuple[float, str]] = [(0.0, a)]
        done: set[str] = set()
        while heap:
            dist, node = heapq.heappop(heap)
            if node in done:
                continue
            done.add(node)
            if node == b:
                break
            for nxt, length in self._adjacent.get(node, []):
                cand = dist + length
                if cand < best.get(nxt, math.inf) - 1e-9:
                    best[nxt] = cand
                    prev[nxt] = node
                    heapq.heappush(heap, (cand, nxt))
        if b not in done:
            raise ValueError(f"no open path from {a} to {b}")
        path = [b]
        while path[-1] != a:
            path.append(prev[path[-1]])
        return path[::-1]


def build_layout(spec: LayoutSpec) -> Layout:
    pitch, bay = spec.aisle_pitch_m, spec.bay_width_m
    back_y = (spec.bays_per_side + 1) * bay
    nodes: dict[str, Node] = {}
    aisles: list[Aisle] = []
    faces: dict[str, Face] = {}

    def add(node_id: str, x: float, y: float, kind: NodeKind) -> None:
        nodes[node_id] = Node(node_id, x, y, kind)

    add("depot", -pitch, -bay, "depot")
    add("W.f", -pitch, 0.0, "corridor")
    add("W.b", -pitch, back_y, "corridor")
    add("E.f", spec.aisles * pitch, 0.0, "corridor")
    add("E.b", spec.aisles * pitch, back_y, "corridor")

    sku_no = 0
    for k in range(spec.aisles):
        aid = f"A{k + 1:02d}"
        x = k * pitch
        add(f"{aid}.f", x, 0.0, "end")
        add(f"{aid}.b", x, back_y, "end")
        slot_ids = [f"{aid}.s{i:02d}" for i in range(spec.bays_per_side)]
        for i, sid in enumerate(slot_ids):
            add(sid, x, (i + 1) * bay, "slot")
            for side in ("L", "R"):
                for level in range(1, spec.levels + 1):
                    sku_no += 1
                    sku = f"S{sku_no:04d}"
                    faces[sku] = Face(sku, aid, sid, side, level)
        if k % 2 == 0:
            aisles.append(Aisle(aid, k, f"{aid}.f", f"{aid}.b", slot_ids))
        else:
            aisles.append(Aisle(aid, k, f"{aid}.b", f"{aid}.f", slot_ids[::-1]))

    layout = Layout(spec.name, bay, nodes, aisles, faces)
    front = ["W.f", *[f"{a.id}.f" for a in aisles], "E.f"]
    back = ["W.b", *[f"{a.id}.b" for a in aisles], "E.b"]
    edges = list(zip(front, front[1:], strict=False)) + list(zip(back, back[1:], strict=False))
    edges += [("W.f", "W.b"), ("E.f", "E.b"), ("depot", "W.f")]
    adjacent: dict[str, list[tuple[str, float]]] = {}
    for u, v in edges:
        length = layout.distance_m(u, v)
        adjacent.setdefault(u, []).append((v, length))
        adjacent.setdefault(v, []).append((u, length))
    layout._adjacent = {n: sorted(adj) for n, adj in adjacent.items()}
    return layout


def load_layout(path: Path) -> Layout:
    spec = LayoutSpec.model_validate(yaml.safe_load(Path(path).read_text()))
    return build_layout(spec)
