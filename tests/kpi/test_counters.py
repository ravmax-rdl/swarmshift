from swarmshift.kpi.counters import KpiCounters

PICK = frozenset({"pick"})


def test_idle_two_free_one_task():
    k = KpiCounters({"W01": PICK, "W02": PICK})
    k.set_free(0, "W01", True)
    k.set_free(0, "W02", True)
    k.task_waiting(10, "pick", +1)
    k.task_waiting(40, "pick", -1)
    k.set_free(40, "W01", False)
    assert k.snapshot(100).idle_while_queued_ms == 60_000


def test_idle_keeps_accumulating_until_snapshot():
    k = KpiCounters({"W01": PICK})
    k.set_free(0, "W01", True)
    k.task_waiting(10, "pick", +1)
    assert k.snapshot(70).idle_while_queued_ms == 60_000


def test_no_idle_without_licensed_work():
    k = KpiCounters({"W01": frozenset({"count"})})
    k.set_free(0, "W01", True)
    k.task_waiting(0, "pick", +1)
    assert k.snapshot(100).idle_while_queued_ms == 0


def test_blocked_sums():
    k = KpiCounters({})
    k.add_blocked(1000)
    k.add_blocked(12000)
    assert k.snapshot(0).blocked_ms == 13000


def test_snapshot_and_summary_counts():
    k = KpiCounters({"W01": PICK})
    k.task_waiting(0, "pick", +1)
    k.task_waiting(0, "pick", +1)
    k.task_waiting(5, "pick", -1)
    k.task_done()
    snap = k.snapshot(60)
    assert (snap.t, snap.tasks_done, snap.tasks_waiting) == (60_000, 1, 1)
    s = k.summary(3600, tasks_created=2, tasks_unfinished=1)
    assert (s.tasks_created, s.tasks_done, s.tasks_unfinished) == (2, 1, 1)


REACH = frozenset({"reach"})


def test_people_idle_uses_licence_classes():
    k = KpiCounters({"W25": REACH})
    k.set_free(0, "W25", True)
    k.task_waiting(0, "replenish", +1)  # the reach licence covers replenish
    snap = k.snapshot(60)
    assert (snap.idle_while_queued_ms, snap.idle_people_ms) == (60_000, 60_000)


def test_vehicle_idle_counts_while_parked_and_its_work_waits():
    k = KpiCounters({}, vehicles={"RT1": "reach_truck", "FL1": "forklift"})
    k.set_vehicle_free(0, "RT1", True)
    k.set_vehicle_free(0, "FL1", True)
    k.task_waiting(10, "putaway", +1)  # needs a reach truck, not a forklift
    k.set_vehicle_free(40, "RT1", False)  # reserved for a driver
    snap = k.snapshot(100)
    assert (snap.idle_vehicles_ms, snap.idle_people_ms) == (30_000, 0)


def test_idle_total_is_people_plus_vehicles():
    k = KpiCounters({"W25": REACH}, vehicles={"RT1": "reach_truck"})
    k.set_free(0, "W25", True)
    k.set_vehicle_free(0, "RT1", True)
    k.task_waiting(0, "replenish", +1)
    s = k.summary(100, tasks_created=1, tasks_unfinished=1)
    assert (s.idle_people_ms, s.idle_vehicles_ms, s.idle_while_queued_ms) == (
        100_000,
        100_000,
        200_000,
    )
