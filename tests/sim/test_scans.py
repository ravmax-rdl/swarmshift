"""Scans: every one is logged, some never reach the system, and the observed state is built
only from those that do (spec §5.4)."""

import yaml
from support import assumptions_with, bare_world
from test_counts import COUNTER
from test_inbound import of
from test_scenario import FULL

from swarmshift.sim.engine import RunSpec, run


def full_log(tmp_path, policy="fifo", assumptions=None, **changes):
    raw = {**FULL, **changes}
    if assumptions is not None:
        raw["assumptions"] = str(assumptions)
    path = tmp_path / "s.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return run(RunSpec(scenario=path, policy=policy)).log


def test_without_missing_scans_the_seen_occupants_are_the_true_ones():
    w = bare_world()
    w.check("A01", +1, "W01")
    assert w.inside["A01"] == w.seen["A01"] == {"W01"} and w.occupancy["A01"] == 1
    w.check("A01", -1, "W01")
    assert w.inside["A01"] == w.seen["A01"] == set() and w.occupancy["A01"] == 0


def test_a_lost_check_out_keeps_a_picker_seen_until_their_next_scan():
    w = bare_world()
    w.check("A01", +1, "W01")
    w.scans_missing = 1.0  # every scan is lost
    w.check("A01", -1, "W01")
    assert w.inside["A01"] == set() and w.seen["A01"] == {"W01"} and w.occupancy["A01"] == 1
    w.scans_missing = 0.0
    assert w.scan("W01", "done", "depot", task="T0001")
    assert w.seen["A01"] == set() and w.occupancy["A01"] == 0


def test_a_pick_scan_shows_a_picker_whose_check_in_was_lost():
    w = bare_world()
    w.scans_missing = 1.0
    w.check("A02", +1, "W01")
    assert w.inside["A02"] == {"W01"} and w.seen["A02"] == set()
    w.scans_missing = 0.0
    face = w.layout.faces["S0011"]
    assert face.aisle == "A02"
    w.scan("W01", "pick", face.id, aisle="A02", task="T0001", sku="S0011")
    assert w.seen["A02"] == {"W01"} and w.occupancy["A02"] == 1


def test_a_face_is_named_by_slot_side_and_level():
    face = bare_world().layout.faces["S0011"]
    assert face.id == f"{face.slot}.{face.side}{face.level}"


def test_every_scan_is_logged_even_when_missing(tmp_path):
    log = full_log(tmp_path, scans_missing=0.3, people=FULL["people"] + [COUNTER])
    scans = of(log, "scan")
    assert {s.kind for s in scans} == {"check_in", "check_out", "pick", "count", "done"}
    lost = [s for s in scans if s.missing]
    assert 0 < len(lost) < len(scans)
    originals = [s for s in scans if s.kind == "pick" and "duplicate" not in (s.truth or [])]
    assert len(originals) == len(of(log, "pick"))


def test_a_lost_done_scan_hides_a_free_person_until_they_radio_in(tmp_path):
    log = full_log(tmp_path, scans_missing=0.5)
    lost = [s for s in of(log, "scan") if s.kind == "done" and s.missing]
    radios = of(log, "wait", reason="radio")
    assert lost and len(radios) == len(lost)
    shift_end = log.header.shift_ms
    for scan, wait in zip(lost, sorted(radios, key=lambda w: (w.t, w.agent)), strict=True):
        assert wait.t == scan.t and wait.t1 == min(scan.t + 180_000, shift_end)
        later = [a.t for a in of(log, "assign", agent=scan.agent) if a.t >= scan.t]
        assert all(t >= wait.t1 for t in later)


def test_duplicate_scans_follow_one_second_later_labelled(tmp_path):
    log = full_log(tmp_path, assumptions=assumptions_with(tmp_path, duplicate_scan_share=0.5))
    scans = of(log, "scan")
    copies = [s for s in scans if "duplicate" in (s.truth or [])]
    assert copies
    for copy in copies:
        assert copy.kind in ("pick", "count") and not copy.missing
        assert any(
            (s.t, s.agent, s.kind, s.location, s.sku) == (copy.t - 1000, *key)
            for s in scans
            if not s.missing and s is not copy
            for key in [(copy.agent, copy.kind, copy.location, copy.sku)]
        )


def test_scan_losses_do_not_move_other_streams(tmp_path):
    def picks(log):
        return [(e.t, e.task, e.lines) for e in of(log, "task_created", cls="pick")]

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    clean = full_log(tmp_path / "a")
    lossy = full_log(tmp_path / "b", scans_missing=0.3)
    assert picks(clean) == picks(lossy)


def test_driver_checks_count_as_unseen_picker_catches(tmp_path):
    from test_separation import EVERYONE

    log = full_log(tmp_path, "swarmshift", scans_missing=0.5, people=EVERYONE)
    checks = of(log, "safety_check")
    caught = [c for c in checks if c.unseen]
    assert caught and log.summary.unseen_picker_catches == len(caught)
