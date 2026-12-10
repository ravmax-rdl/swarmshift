from swarmshift.observe.wms import visible_at_s


def test_visible_at_next_tick():
    assert (visible_at_s(190, 300), visible_at_s(300, 300), visible_at_s(0, 300)) == (300, 300, 0)


def test_just_after_a_tick_waits_for_the_next():
    assert visible_at_s(300.001, 300) == 600
