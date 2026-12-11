"""The WMS's recorded face for each SKU, against where it truly is (spec §5.3).

At shift start a share of SKUs, rounded down to an even number, is drawn and paired off.
Each pair swaps true faces, so each record names its partner's face and every face still
holds one SKU. Picks go by the records. A seen count of either face of a pair fixes both
records: the counter finds the other SKU there, and the WMS re-slots the two.
"""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np

from swarmshift.floor.layout import Face, Layout


class Records:
    def __init__(
        self, layout: Layout, share: float = 0.0, rng: np.random.Generator | None = None
    ) -> None:
        skus = sorted(layout.faces)
        self._recorded: dict[str, Face] = dict(layout.faces)
        self._true: dict[str, Face] = dict(layout.faces)
        self._partner: dict[str, str] = {}
        k = 2 * math.floor(share * len(skus) / 2)
        for a, b in self.pairs(skus, k, rng) if k else []:
            self._true[a] = replace(layout.faces[b], sku=a)
            self._true[b] = replace(layout.faces[a], sku=b)
            self._partner[a], self._partner[b] = b, a
        self._at = {face.id: sku for sku, face in self._true.items()}
        self._recorded_at = {face.id: sku for sku, face in self._recorded.items()}

    @staticmethod
    def pairs(skus: list[str], k: int, rng: np.random.Generator | None) -> list[tuple[str, str]]:
        """k SKUs drawn without replacement, paired in draw order."""
        assert rng is not None, "a share above zero needs a random stream"
        drawn = [str(s) for s in rng.choice(skus, size=k, replace=False)]
        return list(zip(drawn[0::2], drawn[1::2], strict=True))

    def recorded(self, sku: str) -> Face:
        return self._recorded[sku]

    def true(self, sku: str) -> Face:
        return self._true[sku]

    def is_wrong(self, sku: str) -> bool:
        return self._recorded[sku].id != self._true[sku].id

    def recorded_at(self, face_id: str) -> str | None:
        """The SKU the records place at a face."""
        return self._recorded_at.get(face_id)

    def sku_at(self, face_id: str) -> str:
        """The SKU truly at a face."""
        return self._at[face_id]

    def wrong(self) -> tuple[str, ...]:
        return tuple(sorted(s for s in self._recorded if self.is_wrong(s)))

    def fix_at(self, face_id: str) -> tuple[str, ...]:
        """A count at a face fixes the records of its pair; the SKUs fixed, or none."""
        sku = self._at[face_id]
        other = self._partner.pop(sku, None)
        if other is None:
            return ()
        del self._partner[other]
        for s in (sku, other):
            self._recorded[s] = self._true[s]
            self._recorded_at[self._true[s].id] = s
        return tuple(sorted((sku, other)))
