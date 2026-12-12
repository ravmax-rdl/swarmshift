from pathlib import Path

import pytest

from swarmshift.demand.imports import CsvError, read_locations, read_orders
from swarmshift.floor.layout import load_layout
from swarmshift.sim.engine import RunSpec, params_hash, run
from swarmshift.sim.scenario import load_scenario

FULL = Path("data/scenarios/tiny-full.yaml")
HEADER = "order_id,sku,qty,created_at\n"


def floor():
    s = load_scenario(FULL)
    return s, load_layout(s.layout)


def csv(tmp_path, text, name="orders.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def orders(tmp_path, body, header=HEADER, locations=None):
    s, layout = floor()
    return read_orders(csv(tmp_path, header + body), layout, s, locations, 20)


def test_orders_arrive_at_their_first_line_in_time_order(tmp_path):
    got = orders(tmp_path, "B,S0002,1,06:20\nA,S0001,2,06:10:30\nB,S0003,4,06:40\n")
    assert [(t.id, t.created_s) for t in got.tasks] == [("T0001", 630.0), ("T0002", 1200.0)]
    assert [(ln.sku, ln.units) for ln in got.tasks[1].lines] == [("S0002", 1), ("S0003", 4)]
    assert (got.backlog, got.after_shift) == (0, 0)


def test_an_iso_time_is_read_on_the_shift_day(tmp_path):
    got = orders(tmp_path, "A,S0001,1,2010-12-01T06:05:00\n")
    assert got.tasks[0].created_s == 300.0


def test_before_the_shift_waits_at_its_start_and_after_it_is_left_out(tmp_path):
    got = orders(tmp_path, "A,S0001,1,05:40\nB,S0002,1,06:30\nC,S0003,1,07:00\nD,S0004,1,23:10\n")
    assert [(t.id, t.created_s) for t in got.tasks] == [("T0001", 0.0), ("T0002", 1800.0)]
    assert (got.backlog, got.after_shift) == (1, 2)


def test_a_sku_twice_in_one_order_is_one_line(tmp_path):
    got = orders(tmp_path, "A,S0001,2,06:10\nA,S0001,3,06:12\n")
    assert [(ln.sku, ln.units) for ln in got.tasks[0].lines] == [("S0001", 5)]


def test_more_than_20_lines_names_the_row(tmp_path):
    peak = load_scenario(Path("data/scenarios/peak.yaml"))  # tiny-docks has only 20 SKUs
    body = "".join(f"A,S{i:04d},1,06:10\n" for i in range(1, 22))
    path = csv(tmp_path, HEADER + body)
    with pytest.raises(CsvError, match=r"orders.csv row 22: order A has more than 20 lines"):
        read_orders(path, load_layout(peak.layout), peak, None, 20)


def test_a_missing_column_names_the_header(tmp_path):
    with pytest.raises(CsvError, match=r"orders.csv row 1: missing column qty"):
        orders(tmp_path, "A,S0001,06:10\n", header="order_id,sku,created_at\n")


def test_an_empty_file_is_refused(tmp_path):
    with pytest.raises(CsvError, match=r"orders.csv: the file is empty"):
        orders(tmp_path, "", header="")
    with pytest.raises(CsvError, match=r"orders.csv: no order lines"):
        orders(tmp_path, "")


@pytest.mark.parametrize(
    "line, message",
    [
        ("A,S9999,1,06:10", r"row 2, column sku: S9999 is not a SKU on tiny-docks"),
        ("A,S0001,0,06:10", r"row 2, column qty: '0' is not a whole number above 0"),
        ("A,S0001,1.5,06:10", r"row 2, column qty: '1.5' is not a whole number above 0"),
        ("A,S0001,1,6pm", r"row 2, column created_at: '6pm' is not HH:MM, HH:MM:SS"),
        (",S0001,1,06:10", r"row 2, column order_id: empty"),
    ],
)
def test_bad_values_name_the_row_and_column(tmp_path, line, message):
    with pytest.raises(CsvError, match=message):
        orders(tmp_path, line + "\n")


LOCATIONS = "sku,aisle,bay,side,level\n85048,A01,1,L,1\n22961,A02,5,R,1\n"


def test_the_location_master_maps_export_codes_to_faces(tmp_path):
    _, layout = floor()
    codes = read_locations(csv(tmp_path, LOCATIONS, "locations.csv"), layout)
    assert {c: (layout.faces[s].slot, layout.faces[s].side) for c, s in codes.items()} == {
        "85048": ("A01.s00", "L"),
        "22961": ("A02.s04", "R"),
    }
    got = orders(tmp_path, "A,22961,2,06:10\nA,85048,1,06:10\n", locations=codes)
    assert sorted((ln.slot, ln.units) for ln in got.tasks[0].lines) == [
        ("A01.s00", 1),
        ("A02.s04", 2),
    ]


def test_a_code_missing_from_the_location_master_names_the_row(tmp_path):
    _, layout = floor()
    codes = read_locations(csv(tmp_path, LOCATIONS, "locations.csv"), layout)
    with pytest.raises(CsvError, match=r"row 3, column sku: 99999 is not in the location master"):
        orders(tmp_path, "A,85048,1,06:10\nA,99999,1,06:10\n", locations=codes)


@pytest.mark.parametrize(
    "extra, message",
    [
        ("11111,A01,1,L,1", r"locations.csv row 4: 11111 and 85048 are both at A01 bay 1 side L"),
        ("11111,A01,6,L,1", r"locations.csv row 4: no face at A01 bay 6 side L level 1"),
        ("11111,A09,1,L,1", r"locations.csv row 4: no face at A09 bay 1 side L level 1"),
        ("85048,A01,2,L,1", r"locations.csv row 4: 85048 is listed twice"),
        ("11111,A01,0,L,1", r"locations.csv row 4, column bay: '0' is not a whole number above 0"),
    ],
)
def test_bad_locations_name_the_row(tmp_path, extra, message):
    _, layout = floor()
    with pytest.raises(CsvError, match=message):
        read_locations(csv(tmp_path, LOCATIONS + extra + "\n", "locations.csv"), layout)


def sample(tmp_path):
    body = "".join(f"O{i},S{1 + i % 20:04d},{1 + i % 3},06:{i:02d}\n" for i in range(0, 50, 2))
    return csv(tmp_path, HEADER + body)


def test_imported_orders_get_docks_and_due_times(tmp_path):
    log = run(RunSpec(scenario=FULL, orders_csv=sample(tmp_path))).log
    created = [e for e in log.events if e.type == "task_created" and e.cls == "pick"]
    assert len(created) == 25 and {e.dock for e in created} == {"D1"}
    early = [e for e in created if e.t < 1_800_000]  # cut-off 06:30, truck 06:45
    assert early and all(e.due == 2_700_000 for e in early)


def test_run_with_sample_orders_is_deterministic(tmp_path):
    from swarmshift.log.writer import write_log

    for name in ("a", "b"):
        write_log(run(RunSpec(scenario=FULL, orders_csv=sample(tmp_path))).log, tmp_path / name)
    assert (tmp_path / "a").read_bytes() == (tmp_path / "b").read_bytes()


def test_orders_file_is_in_the_header_and_hash(tmp_path):
    import hashlib

    path = sample(tmp_path)
    log = run(RunSpec(scenario=FULL, orders_csv=path)).log
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:8]
    assert log.header.params.orders_file == f"orders.csv#{digest}"
    before = params_hash(RunSpec(scenario=FULL, orders_csv=path))
    assert before != params_hash(RunSpec(scenario=FULL))
    path.write_text(path.read_text(encoding="utf-8") + "Z,S0001,1,06:59\n", encoding="utf-8")
    assert params_hash(RunSpec(scenario=FULL, orders_csv=path)) != before
    assert run(RunSpec(scenario=FULL)).log.header.params.orders_file is None


def test_an_orders_file_cannot_be_scaled_or_located_alone(tmp_path):
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="can't be scaled"):
        RunSpec(scenario=FULL, orders_csv=sample(tmp_path), orders_pct=130)
    with pytest.raises(ValidationError, match="needs an orders file"):
        RunSpec(scenario=FULL, locations_csv=tmp_path / "locations.csv")
