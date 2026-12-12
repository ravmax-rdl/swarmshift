"""The scan anomaly detector: features, the rule, the forest, and what a flag does (§5.7)."""

import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml
from sklearn.ensemble import IsolationForest
from support import assumptions_with, docks_layout, estimator, person, state, task

from swarmshift.ml.anomaly import (
    NEVER_S,
    SCAN_FEATURES,
    Detector,
    Forest,
    Scan,
    ScanBook,
    ScanRow,
    detector_scores,
    rule_fires,
    train_detector,
)
from swarmshift.ml.store import ModelSet
from swarmshift.policies.swarmshift.dispatcher import Dispatcher
from swarmshift.policies.swarmshift.params import SwarmshiftParams
from swarmshift.sim.engine import RunSpec, run

SCENARIOS = Path("data/scenarios")


def all_wrong(tmp_path: Path) -> Path:
    """tiny-full with every SKU's record swapped with another's."""
    raw = yaml.safe_load((SCENARIOS / "tiny-full.yaml").read_text(encoding="utf-8"))
    for key in ("layout", "assumptions"):
        raw[key] = str((SCENARIOS / raw[key]).resolve())
    if raw.get("orders", {}).get("demand"):
        raw["orders"]["demand"] = str((SCENARIOS / raw["orders"]["demand"]).resolve())
    raw["assumptions"] = str(assumptions_with(tmp_path, wrong_location_share=1.0))
    path = tmp_path / "wrong.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return path


class AwayFromRecord:
    """A stand-in detector: fires on any scan away from the SKU's recorded face."""

    threshold = 0.5

    def score(self, x: np.ndarray) -> np.ndarray:
        return (x[:, SCAN_FEATURES.index("distance_m")] > 0).astype(float)

    def judge(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        scores = self.score(x)
        return scores, scores > self.threshold


def detecting() -> ModelSet:
    return ModelSet(detector=AwayFromRecord(), files={"anomaly": "stub#00000000"})


def test_the_forest_scores_as_scikit_learn_does():
    rng = np.random.default_rng(0)
    x = np.vstack([rng.normal(0, 1, (1500, 4)), rng.normal(6, 1, (40, 4))])
    fitted = IsolationForest(
        n_estimators=50, max_samples=128, contamination=0.03, random_state=0
    ).fit(x)
    forest = Forest.from_sklearn(fitted)
    assert np.allclose(forest.score(x), -fitted.score_samples(x), rtol=0, atol=1e-12)
    detector = Detector(forest, -fitted.offset_)
    assert (detector.score(x) > detector.threshold).tolist() == (fitted.predict(x) == -1).tolist()


def test_a_saved_detector_loads_and_scores_the_same(tmp_path):
    x = np.random.default_rng(1).normal(0, 1, (500, 4))
    rows = [ScanRow(tuple(r), (), False) for r in x]
    detector = train_detector(rows, contamination=0.02)
    detector.save(tmp_path / "a.npz")
    again = Detector.load(tmp_path / "a.npz")
    assert np.array_equal(again.score(x), detector.score(x))
    assert again.threshold == detector.threshold


def test_a_score_within_rounding_of_the_threshold_is_not_flagged():
    x = np.random.default_rng(1).normal(0, 1, (500, 4))
    detector = train_detector([ScanRow(tuple(r), (), False) for r in x], contamination=0.02)
    score = float(detector.score(x[:1])[0])
    for threshold in (np.nextafter(score, 0.0), score, np.nextafter(score, 1.0)):
        scores, flagged = Detector(detector.forest, float(threshold)).judge(x[:1])
        assert scores[0] == score and not flagged[0]
    assert Detector(detector.forest, score - 1e-6).judge(x[:1])[1][0]


def _cpu_features() -> dict:
    from numpy._core._multiarray_umath import __cpu_features__

    return __cpu_features__


@pytest.mark.skipif(
    not _cpu_features().get("X86_V4"), reason="NumPy has no AVX-512 code to switch off here"
)
def test_flags_do_not_depend_on_the_cpu_code_numpy_picks(tmp_path):
    """tiny-full seed 3 has a scan that scores exactly at the threshold with NumPy's
    AVX-512 code and 1 ULP above it without: the same run must give the same log."""
    logs = []
    for i, off in enumerate((None, "X86_V4 AVX512_ICL AVX512_SPR")):
        env = {k: v for k, v in os.environ.items() if k != "NPY_DISABLE_CPU_FEATURES"}
        if off:
            env["NPY_DISABLE_CPU_FEATURES"] = off
        out = tmp_path / f"{i}.json.gz"
        args = ["run", "--scenario", str(SCENARIOS / "tiny-full.yaml"), "--policy", "swarmshift"]
        args += ["--models", "anomaly", "--seed", "3", "-o", str(out)]
        subprocess.run([sys.executable, "-m", "swarmshift", *args], env=env, check=True)
        logs.append(out.read_bytes())
    assert logs[0] == logs[1]


def scan(sku, location, recorded, t=0, kind="pick", qty=None, book=None, agent="W01"):
    return Scan(t, agent, kind, location, sku, recorded.id, qty, book, ())


def test_the_rule_fires_outside_the_recorded_faces_aisle():
    layout = docks_layout()
    sku, face = next((s, f) for s, f in layout.faces.items() if f.aisle == "A01")
    other = next(f for f in layout.faces.values() if f.aisle == "A02")
    assert rule_fires(scan(sku, other.id, face))
    assert not rule_fires(scan(sku, face.id, face))


def test_scan_features():
    layout = docks_layout()
    book = ScanBook(layout)
    sku, face = next(iter(layout.faces.items()))
    other = next(f for f in layout.faces.values() if f.slot != face.slot)
    first = dict(zip(SCAN_FEATURES, book.features(scan(sku, face.id, face)), strict=True))
    assert first == {"distance_m": 0, "log_since_s": math.log1p(NEVER_S), "copies": 0, "off": 0}
    book.arrived(scan(sku, face.id, face))
    again = dict(zip(SCAN_FEATURES, book.features(scan(sku, face.id, face, t=1000)), strict=True))
    assert again["copies"] == 1 and again["log_since_s"] == math.log1p(1)
    away = book.features(scan(sku, other.id, face, t=9000, agent="W02"))
    assert away[0] == layout.distance_m(face.slot, other.slot) > 0 and away[2] == 0
    counted = scan(sku, face.id, face, t=20000, kind="count", qty=7, book=5)
    assert book.features(counted)[SCAN_FEATURES.index("off")] == 2


def test_detector_scores_rule_model_and_both():
    rows = [
        ScanRow((1, 0, 0, 0), ("wrong_location",), True),  # both find it
        ScanRow((0, 0, 1, 0), ("duplicate",), False),  # the model alone
        ScanRow((0, 0, 0, 0), ("mismatch",), False),  # neither
        ScanRow((0, 0, 0, 0), (), True),  # the rule's false alarm
    ]

    class FirstTwo:
        threshold = 0.5

        def judge(self, x):
            scores = np.array([1.0, 1.0, 0.0, 0.0])
            return scores, scores > self.threshold

    got = detector_scores(rows, FirstTwo())
    assert got["anomalies"] == 3 and got["scans"] == 4
    assert got["rule"] == {"flagged": 2, "found": 1, "precision": 0.5, "recall": 1 / 3}
    assert got["model"] == {"flagged": 2, "found": 2, "precision": 1.0, "recall": 2 / 3}
    assert got["both"] == {"flagged": 3, "found": 2, "precision": 2 / 3, "recall": 2 / 3}


def test_a_flag_counts_the_face_once_and_hints_later_picks(tmp_path):
    log = run(RunSpec(scenario=all_wrong(tmp_path), policy="swarmshift"), models=detecting()).log
    flags = [e for e in log.events if e.type == "flag"]
    assert flags and all(f.model and f.score == 1.0 for f in flags)
    created = {e.task: e for e in log.events if e.type == "task_created"}
    counts = [f.count for f in flags if f.count]
    assert counts and all(created[c].cls == "count" for c in counts)
    done = {e.task: e.t for e in log.events if e.type in ("task_done", "task_cancelled")}
    for f in flags:  # no second count of a face while one is queued for it
        if f.count is None and f.hint is not None:
            assert any(
                g.location == f.location and g.count and g.t <= f.t < done.get(g.count, 1e12)
                for g in flags
            )
    visible = {e.task: e.t for e in log.events if e.type == "task_visible"}
    hinted = {}
    for f in flags:
        hinted.setdefault(f.sku, (f.t, f.hint))
    later = [
        p
        for p in log.events
        if p.type == "pick" and p.sku in hinted and visible[p.task] > hinted[p.sku][0]
    ]
    assert later and all(not p.wrong_location for p in later)


def test_baselines_never_flag(tmp_path):
    log = run(RunSpec(scenario=all_wrong(tmp_path), policy="fifo"), models=detecting()).log
    assert not any(e.type == "flag" for e in log.events)


def test_the_reserve_pool_counts_a_flagged_face_first():
    counter = person("W09", role="count", licences=("count", "pick"))
    d = Dispatcher(SwarmshiftParams(), np.random.default_rng(0), estimator(), (counter,))
    old = task("CC0001", cls="count", created_ms=0)
    flagged = type(old)(**{**task("CC0009", cls="count", created_ms=60_000).__dict__})
    flagged = type(old)(**{**flagged.__dict__, "flagged": True})
    choice = d.choose(state(old, flagged, now_ms=120_000), counter, lambda aisle: True)
    assert choice.task_id == "CC0009"


def test_a_run_collects_every_arrived_sku_scan_with_its_labels(tmp_path):
    result = run(RunSpec(scenario=all_wrong(tmp_path)), models=ModelSet.none(), collect=True)
    sku_scans = [e for e in result.log.events if e.type == "scan" and e.kind in ("pick", "count")]
    last_tick = (result.log.header.shift_ms - 1) // 300_000 * 300_000
    arrived = [e for e in sku_scans if not e.missing and e.t <= last_tick]  # scored at a tick
    rows = result.samples.scans
    assert len(rows) == len(arrived)
    assert all(isinstance(r, ScanRow) and len(r.features) == len(SCAN_FEATURES) for r in rows)
    wrong = [r for r in rows if "wrong_location" in r.labels]
    assert wrong and any(r.rule for r in wrong)


@pytest.mark.parametrize("policy", ["swarmshift"])
def test_every_model_on_twice_gives_the_same_bytes(tmp_path, policy):
    from test_forecast import Fixed
    from test_task_times import PerPerson

    models = ModelSet(
        forecaster=Fixed(pick=3, replenish=1),
        task_times=PerPerson(),
        detector=AwayFromRecord(),
        files={"anomaly": "a#0", "forecaster": "f#0", "task_times": "t#0"},
    )
    spec = RunSpec(scenario=all_wrong(tmp_path), policy=policy)
    first = run(spec, models=models).log.model_dump_json()
    assert run(spec, models=models).log.model_dump_json() == first


def flag_at(world, sku: str, location: str) -> None:
    """A rule flag on a pick scan of `sku` at `location`."""
    recorded = world.records.recorded(sku).id
    scan = Scan(0, "W01", "pick", location, sku, recorded, None, None, ())
    world._flag(scan, True, False, 1.0, 0.0)


def test_a_flag_also_hints_the_sku_it_displaced_to_the_vacated_face():
    from support import bare_world

    from swarmshift.sim.records import Records

    world = bare_world(policy="swarmshift")
    world.records = Records(world.layout, 0.3, np.random.default_rng(1))
    x = world.records.wrong()[0]
    g = world.records.true(x).id  # where x truly is: y's recorded face
    y = world.records.recorded_at(g)
    f = world.records.recorded(x).id  # x's recorded face, where y truly is
    flag_at(world, x, g)
    assert world.hints == {x: g, y: f}
    assert world.face_for(y).id == world.records.true(y).id


def test_the_displaced_hint_never_overrides_a_hint_of_its_own():
    from support import bare_world

    from swarmshift.sim.records import Records

    world = bare_world(policy="swarmshift")
    world.records = Records(world.layout, 0.3, np.random.default_rng(1))
    x = world.records.wrong()[0]
    g = world.records.true(x).id
    y = world.records.recorded_at(g)
    world.hints[y] = "A01.s00.L1"
    flag_at(world, x, g)
    assert world.hints[y] == "A01.s00.L1"


def test_live_lists_save_wrong_location_picks(tmp_path, monkeypatch):
    from swarmshift.policies.swarmshift import SwarmshiftPolicy

    def wrong_picks() -> int:
        spec = RunSpec(scenario=all_wrong(tmp_path), policy="swarmshift")
        return run(spec, models=detecting()).log.summary.wrong_location_picks

    live = wrong_picks()
    monkeypatch.setattr(SwarmshiftPolicy, "live_lists", False)
    assert live < wrong_picks()
