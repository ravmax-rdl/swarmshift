from support import estimator, task


def test_travel_follows_the_open_graph():
    est = estimator()
    assert est.travel_s("depot", "A01.f") == 5.0
    assert (
        est.travel_s("depot", "A02.b") == 20.0
    )  # A02 is entered from the back; lanes are no shortcut
    assert est.travel_s("A01.f", "A02.b") == 21.0
    assert est.travel_s("A01.f", "A01.f") == 0.0


def test_standard_task_time():
    est = estimator()
    assert est.task_s(task("T", ("A01",), lines=1)) == 41.0  # 12 m lane + 17 m to the depot + 12 s
    assert est.task_s(task("T", ("A02",), lines=1)) == 32.0  # 12 + 8 + 12
    assert est.task_s(task("T", ("A01", "A02"), lines=3)) == 71.0  # 12 + 3 + 12 + 8 m, + 36 s


def test_entry_names_the_aisle_entry():
    est = estimator()
    assert (est.entry("A01"), est.entry("A02")) == ("A01.f", "A02.b")
