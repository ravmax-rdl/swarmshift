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
