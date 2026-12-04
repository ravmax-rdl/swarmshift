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


def test_estimator_replenish_standard_time():
    from support import docks_layout

    est = estimator(docks_layout())
    rp = task("RP0001", ("A01",), cls="replenish", start="RS01", end="A01.b", vehicle="reach_truck")
    # 13 m RS01 -> A01.f at 2.0 m/s, the 12 m lane at 1.0 m/s, then lift and lower at 40 s each
    assert est.task_s(rp) == 6.5 + 12.0 + 80.0


def test_estimator_unload_standard_time():
    from support import docks_layout

    est = estimator(docks_layout())
    ul = task("UL0001", (), cls="unload", start="D1", end="ST1", vehicle="forklift")
    assert est.task_s(ul) == 4.0 / 2.5 + 60.0  # dock to staging at 2.5 m/s, one pallet handled


def test_start_falls_back_to_the_first_aisle_entry():
    est = estimator()
    assert est.start(task("T", ("A02",))) == "A02.b"
    assert est.start(task("RP", ("A01",), cls="replenish", start="A01.f")) == "A01.f"
