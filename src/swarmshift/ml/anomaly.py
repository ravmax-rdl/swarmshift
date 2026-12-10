"""The scan anomaly detector (spec §5.7): which SKU scans look wrong.

At each WMS export tick the SKU scans that arrived since are scored in time order. Each
scan's features: metres from where it was scanned to the SKU's face in the records as they
stood when it was scanned (the record it contradicts, if any), the log of
seconds since that SKU's last arrived scan, copies of the same scan in the last 5 s, and
the units a count is off the stock book. The book is the true units: picks and refills are
recorded as they happen, so only the injected count errors put a count off it. A fixed rule
fires when the SKU was scanned outside its recorded face's aisle. A scan is flagged when
the rule or the model fires. It scores scans, never people: no feature names who scanned.

The model is a scikit-learn IsolationForest, scored here by a numpy copy of its fitted trees
(`Forest`), which gives scikit-learn's scores in microseconds rather than milliseconds a
scan. Its file is a zip written with fixed timestamps, so the same forest gives the same
bytes.
"""

from __future__ import annotations

import io
import math
import zipfile
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np

from swarmshift.floor.layout import Layout
from swarmshift.ml.samples import Table

SCAN_FEATURES = ("distance_m", "log_since_s", "copies", "off")
NEVER_S = 8 * 3600  # seconds since the last scan, for an SKU not scanned yet this shift
COPY_WINDOW_MS = 5000
TREES = 100
SAMPLES = 256
CHUNK = 8192  # scans scored at once, to bound the memory of scoring a whole test set
# A scan's summed depth within this share of the threshold's depth is at the threshold, and a
# scan at the threshold is not flagged (scikit-learn's rule). Scans with the same features
# score exactly at the threshold, and 2 ** x differs in its last bit between the CPU code
# NumPy picks, so a decision on the score itself flags them on one machine and not another.
TIE = 1e-9


@dataclass(frozen=True)
class Scan:
    t: int  # ms
    agent: str
    kind: str  # pick or count
    location: str  # the face scanned, e.g. A03.s07.R2
    sku: str
    recorded: str  # the SKU's face in the WMS's records when it was scanned
    qty: int | None  # units a count found
    book: int | None  # units the stock book held for the SKU when it was counted
    truth: tuple[str, ...]  # the injected errors, for evaluation only

    @property
    def slot(self) -> str:
        return self.location.rsplit(".", 1)[0]

    @property
    def aisle(self) -> str:
        return self.location.split(".", 1)[0]

    @property
    def recorded_slot(self) -> str:
        return self.recorded.rsplit(".", 1)[0]


class ScanRow(NamedTuple):
    features: tuple[float, ...]
    labels: tuple[str, ...]  # the scan's injected errors; empty for a good scan
    rule: bool


class ScanBook:
    """What the WMS remembers of the scans that arrived: each SKU's last scan, and the
    scans of the last few seconds."""

    def __init__(self, layout: Layout) -> None:
        self.layout = layout
        self._last: dict[str, int] = {}
        self._recent: deque[Scan] = deque()

    def features(self, scan: Scan) -> list[float]:
        while self._recent and self._recent[0].t <= scan.t - COPY_WINDOW_MS:
            self._recent.popleft()
        same = (scan.agent, scan.kind, scan.location, scan.sku)
        copies = sum(1 for s in self._recent if (s.agent, s.kind, s.location, s.sku) == same)
        last = self._last.get(scan.sku)
        since_s = NEVER_S if last is None else (scan.t - last) / 1000
        off = 0
        if scan.kind == "count" and scan.qty is not None and scan.book is not None:
            off = abs(scan.qty - scan.book)
        distance = self.layout.distance_m(scan.slot, scan.recorded_slot)
        return [distance, math.log1p(max(0.0, since_s)), float(copies), float(off)]

    def arrived(self, scan: Scan) -> None:
        self._last[scan.sku] = scan.t
        self._recent.append(scan)


def rule_fires(scan: Scan) -> bool:
    """The fixed rule: the SKU was scanned outside the aisle of its recorded face."""
    return scan.aisle != scan.recorded.split(".", 1)[0]


def _average_path_length(n: float) -> float:
    """scikit-learn's c(n): the mean path length of an unsuccessful search in n points."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1.0) + np.euler_gamma) - 2.0 * (n - 1.0) / n


class Forest:
    """An IsolationForest's trees as arrays: `score` is `-IsolationForest.score_samples`."""

    def __init__(self, arrays: dict[str, np.ndarray]) -> None:
        self.a = arrays
        self._trees = np.arange(len(arrays["feature"]))[:, None]

    @classmethod
    def from_sklearn(cls, fitted) -> Forest:
        trees = fitted.estimators_
        size = max(t.tree_.node_count for t in trees)
        feature = np.full((len(trees), size), -2, dtype=np.int64)
        threshold = np.zeros((len(trees), size))
        left = np.full((len(trees), size), -1, dtype=np.int64)
        right = np.full((len(trees), size), -1, dtype=np.int64)
        value = np.zeros((len(trees), size))
        for i, (tree, columns) in enumerate(zip(trees, fitted.estimators_features_, strict=True)):
            t, k = tree.tree_, tree.tree_.node_count
            f = np.asarray(t.feature)  # a tree's columns index the features it was given
            feature[i, :k] = np.where(f >= 0, np.asarray(columns)[np.maximum(f, 0)], -2)
            threshold[i, :k] = t.threshold
            left[i, :k] = t.children_left
            right[i, :k] = t.children_right
            value[i, :k] = (
                fitted._decision_path_lengths[i] + fitted._average_path_length_per_tree[i] - 1.0
            )
        c = np.array([len(trees) * _average_path_length(fitted._max_samples)])
        names = ("feature", "threshold", "left", "right", "value", "denominator")
        return cls(dict(zip(names, (feature, threshold, left, right, value, c), strict=True)))

    def score(self, x: np.ndarray) -> np.ndarray:
        """Anomaly scores, 0 to 1: higher is stranger."""
        return self.score_of(self.depths(x))

    def score_of(self, depths: np.ndarray) -> np.ndarray:
        return 2.0 ** (-depths / self.a["denominator"][0])

    def depths(self, x: np.ndarray) -> np.ndarray:
        """Each scan's path lengths summed over the trees. Only additions, in a fixed order,
        so every CPU gets the same sums. Features are compared as float32, as scikit-learn's
        trees compare them."""
        x = np.asarray(x, dtype=np.float32).astype(np.float64)
        if len(x) <= CHUNK:
            return self._depths(x)
        return np.concatenate([self._depths(x[i : i + CHUNK]) for i in range(0, len(x), CHUNK)])

    def _depths(self, x: np.ndarray) -> np.ndarray:
        a, trees = self.a, self._trees
        cols = np.arange(x.shape[0])[None, :]
        nodes = np.zeros((len(trees), x.shape[0]), dtype=np.int64)
        while True:
            lefts = a["left"][trees, nodes]
            leaf = lefts == -1
            if leaf.all():
                break
            value = x[cols, np.maximum(a["feature"][trees, nodes], 0)]
            step = np.where(value <= a["threshold"][trees, nodes], lefts, a["right"][trees, nodes])
            nodes = np.where(leaf, nodes, step)
        return np.add.reduce(a["value"][trees, nodes], axis=0)  # tree by tree, in order


class Detector:
    """The forest and the score above which it flags a scan."""

    def __init__(self, forest: Forest, threshold: float) -> None:
        self.forest = forest
        self.threshold = float(threshold)
        # score > threshold  <=>  depth < -denominator * log2(threshold), less the tie margin
        denominator = float(forest.a["denominator"][0])
        self._flag_below = (
            -denominator * math.log2(self.threshold) * (1.0 - TIE)
            if self.threshold > 0
            else math.inf
        )

    def score(self, x: np.ndarray) -> np.ndarray:
        return self.forest.score(x)

    def judge(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Scores and flags. A flag is decided on the summed depth, never on the score."""
        depths = self.forest.depths(x)
        return self.forest.score_of(depths), depths < self._flag_below

    def save(self, path: Path) -> None:
        arrays = {**self.forest.a, "flag_above": np.array([self.threshold])}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name in sorted(arrays):
                buf = io.BytesIO()
                np.save(buf, arrays[name], allow_pickle=False)
                info = zipfile.ZipInfo(f"{name}.npy", date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, buf.getvalue())

    @classmethod
    def load(cls, path: Path) -> Detector:
        with np.load(path, allow_pickle=False) as data:
            arrays = {k: data[k] for k in data.files}
        threshold = float(arrays.pop("flag_above")[0])
        return cls(Forest(arrays), threshold)


def table(rows: Sequence[ScanRow] | Table) -> Table:
    """Scan rows as arrays; `labelled` says whether a scan carries any injected error."""
    if isinstance(rows, Table):
        return rows
    return Table.of(
        [r.features for r in rows],
        len(SCAN_FEATURES),
        labelled=np.array([bool(r.labels) for r in rows], dtype=bool),
        rule=np.array([r.rule for r in rows], dtype=bool),
    )


def train_detector(rows: Sequence[ScanRow] | Table, contamination: float) -> Detector:
    from sklearn.ensemble import IsolationForest

    x = table(rows).x.astype(np.float32)
    fitted = IsolationForest(
        n_estimators=TREES,
        max_samples=min(SAMPLES, len(x)),
        contamination=contamination,
        random_state=0,
    ).fit(x)
    return Detector(Forest.from_sklearn(fitted), -fitted.offset_)


def _rates(flagged: np.ndarray, positive: np.ndarray) -> dict[str, float | int | None]:
    found = int(np.sum(flagged & positive))
    n_flagged, n_positive = int(np.sum(flagged)), int(np.sum(positive))
    return {
        "flagged": n_flagged,
        "found": found,
        "precision": found / n_flagged if n_flagged else None,
        "recall": found / n_positive if n_positive else None,
    }


def detector_scores(rows: Sequence[ScanRow] | Table, detector) -> dict:
    """Precision and recall against the injected errors, for the rule alone, the model
    alone and the two together."""
    t = table(rows)
    positive, rule = t.cols["labelled"], t.cols["rule"]
    model = detector.judge(t.x)[1]
    return {
        "scans": len(t),
        "anomalies": int(positive.sum()),
        "rule": _rates(rule, positive),
        "model": _rates(model, positive),
        "both": _rates(rule | model, positive),
    }
