import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from swarmshift.cli import main
from swarmshift.log.index import build_index, write_index
from swarmshift.log.writer import read_log

TINY = "data/scenarios/tiny.yaml"


def test_run_writes_into_missing_dir(tmp_path):
    out = tmp_path / "new" / "dir" / "x.json.gz"
    assert main(["run", "--scenario", TINY, "--seed", "0", "-o", str(out)]) == 0
    assert read_log(out).header.run.seed == 0


def test_run_rejects_bad_seed(capsys):
    assert main(["run", "--scenario", TINY, "--seed", "1000", "-o", "x"]) == 2
    assert "seed" in capsys.readouterr().err


def test_run_rejects_unknown_policy(tmp_path, capsys):
    out = tmp_path / "x.json.gz"
    assert main(["run", "--scenario", TINY, "--policy", "nope", "-o", str(out)]) == 2
    assert "fifo" in capsys.readouterr().err and not out.exists()


def test_hash_seed_does_not_change_output(tmp_path):
    for hs in ("1", "2"):
        cmd = [sys.executable, "-m", "swarmshift", "run", "--scenario", TINY]
        subprocess.run(
            [*cmd, "-o", str(tmp_path / f"{hs}.gz")],
            env={**os.environ, "PYTHONHASHSEED": hs},
            check=True,
        )
    assert (tmp_path / "1.gz").read_bytes() == (tmp_path / "2.gz").read_bytes()


def test_log_schema_command(tmp_path):
    out = tmp_path / "schema.json"
    assert main(["log", "schema", "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["title"] == "RunLog"
    assert main(["log", "schema", "--summary", "-o", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["title"] == "GridSummary"


def test_index_lists_runs(tmp_path):
    for name, seed in (("b", 1), ("a", 0)):
        main(
            [
                "run",
                "--scenario",
                TINY,
                "--seed",
                str(seed),
                "-o",
                str(tmp_path / f"{name}.json.gz"),
            ]
        )
    idx = build_index(tmp_path)
    assert [(r.id, r.policy, r.seed) for r in idx] == [("a", "fifo", 0), ("b", "fifo", 1)]
    assert main(["index", "--runs", str(tmp_path)]) == 0
    entries = json.loads((tmp_path / "index.json").read_text(encoding="utf-8"))
    assert [e["id"] for e in entries] == ["a", "b"] and entries[0]["scenario"] == "tiny"
    assert write_index(tmp_path) == tmp_path / "index.json"


def test_run_takes_order_volume(tmp_path):
    out = tmp_path / "x.json.gz"
    assert main(["run", "--scenario", TINY, "--orders-pct", "130", "-o", str(out)]) == 0
    assert read_log(out).header.params.orders_pct == 130


def test_run_rejects_order_volume_out_of_bounds(capsys):
    assert main(["run", "--scenario", TINY, "--orders-pct", "300", "-o", "x"]) == 2
    assert "between 50 and 200" in capsys.readouterr().err


def test_run_takes_policy_params(tmp_path, capsys):
    out = tmp_path / "x.json.gz"
    args = ["run", "--scenario", TINY, "--policy", "swarmshift", "-o", str(out)]
    assert main([*args, "--param", "k_star=2"]) == 0
    assert read_log(out).header.params.policy["k_star"] == 2
    assert main([*args, "--param", "kstar=2"]) == 2
    assert "kstar" in capsys.readouterr().err
    assert main([*args, "--param", "k_star"]) == 2
    assert "NAME=VALUE" in capsys.readouterr().err


def test_run_refuses_a_non_finite_param(tmp_path, capsys):
    args = ["run", "--scenario", TINY, "--policy", "swarmshift", "-o", str(tmp_path / "x.gz")]
    assert main([*args, "--param", "t_hold_s=inf"]) == 2
    assert "t_hold_s" in capsys.readouterr().err


def test_set_staff_absent_and_scans_missing(tmp_path):
    out = tmp_path / "x.json.gz"
    sets = ["--set", "staff_absent=0.34", "--set", "scans_missing=0.2", "--set", "orders=1.3"]
    assert main(["run", "--scenario", TINY, *sets, "-o", str(out)]) == 0
    log = read_log(out)
    params = log.header.params
    assert (params.absent_pct, params.scans_missing_pct, params.orders_pct) == (34, 20, 130)
    assert sum(1 for a in log.header.agents if a.absent) == 1  # floor(0.34 x 3)
    assert any(e.type == "scan" and e.missing for e in log.events)


@pytest.mark.parametrize(
    ("item", "message"),
    [
        (
            "crew=0.1",
            "unknown --set key 'crew'; known keys: orders, scans_missing, staff, staff_absent, "
            "task_times",
        ),
        ("staff_absent=0.6", "staff_absent must be between 0 and 0.5, got 0.6"),
        ("scans_missing=-0.1", "scans_missing must be between 0 and 0.5, got -0.1"),
        ("orders=2.5", "orders must be between 0.5 and 2, got 2.5"),
        ("orders=lots", "orders must be a number, got 'lots'"),
        ("staff_absent=0.155", "staff_absent must be a whole percentage, e.g. 0.15"),
        ("staff_absent", "--set wants KEY=VALUE, got 'staff_absent'"),
    ],
)
def test_set_refuses_unknown_keys_and_out_of_range_values(tmp_path, capsys, item, message):
    out = tmp_path / "x.json.gz"
    assert main(["run", "--scenario", TINY, "--set", item, "-o", str(out)]) == 2
    assert message in capsys.readouterr().err and not out.exists()


def test_overrides_file_is_applied(tmp_path, capsys):
    path, out = tmp_path / "o.yaml", tmp_path / "x.json.gz"
    args = ["run", "--scenario", TINY, "--overrides", str(path), "-o", str(out)]
    path.write_text('- {t: "06:20", type: reassign, task: T0030, worker: W01}\n', encoding="utf-8")
    assert main(args) == 0
    log = read_log(out)
    spec = {"t": "06:20", "type": "reassign", "task": "T0030", "worker": "W01"}
    assert log.header.params.overrides == [spec]
    assert [e.spec for e in log.events if e.type == "override"] == [spec]
    out.unlink()
    for text, message in [
        ('- {t: "06:20", type: reassign, task: T0030, worker: W09}\n', "worker W09"),
        ('- {t: "06:20", type: teleport}\n', f"--overrides {path}"),
        ("{t: 06:20}\n", f"--overrides {path}: wants a list of overrides"),
    ]:
        path.write_text(text, encoding="utf-8")
        assert main(args) == 2
        assert message in capsys.readouterr().err and not out.exists()
    path.unlink()
    assert main(args) == 2 and f"--overrides {path}" in capsys.readouterr().err


def _workbook_zip(tmp_path):
    import zipfile
    from datetime import datetime

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price"])
    for i in range(4):
        ws.append([489434 + i, 85048 + i % 2, "LIGHTS", 2, datetime(2010, 12, 1, 9, 10 * i), 1.5])
    xlsx = tmp_path / "online_retail_II.xlsx"
    wb.save(xlsx)
    zipped = tmp_path / "online_retail_ii.zip"
    with zipfile.ZipFile(zipped, "w") as z:
        z.write(xlsx, xlsx.name)
    return zipped


def test_data_build_writes_a_profile(tmp_path, capsys):
    from swarmshift.demand.profile import load_profile

    out = tmp_path / "demand" / "p.json"
    assert main(["data", "build", "--zip", str(_workbook_zip(tmp_path)), "-o", str(out)]) == 0
    p = load_profile(out)
    assert (p.orders, p.skus, p.source["licence"]) == (4, [("85048", 2), ("85049", 2)], "CC BY 4.0")
    assert "4 orders" in capsys.readouterr().out


def test_data_build_without_the_download_says_to_fetch(tmp_path, capsys):
    assert main(["data", "build", "--zip", str(tmp_path / "none.zip"), "-o", "x.json"]) == 1
    assert "swarmshift data fetch" in capsys.readouterr().err


def test_data_fetch_refuses_a_download_with_the_wrong_hash(tmp_path, monkeypatch, capsys):
    from swarmshift.demand import uci

    junk = tmp_path / "junk.zip"
    junk.write_bytes(b"not the dataset")
    monkeypatch.setattr(uci, "UCI_URL", junk.as_uri())
    dest = tmp_path / "raw" / "online_retail_ii.zip"
    assert main(["data", "fetch", "--dest", str(dest)]) == 1
    assert "sha256" in capsys.readouterr().err and not dest.exists()
    assert not list(dest.parent.iterdir())


def test_data_fetch_keeps_a_file_that_matches(tmp_path, monkeypatch, capsys):
    from swarmshift.demand import uci

    dest = tmp_path / "online_retail_ii.zip"
    dest.write_bytes(b"pretend dataset")
    monkeypatch.setattr(uci, "UCI_SHA256", uci.sha256(dest))
    monkeypatch.setattr(uci, "UCI_URL", (tmp_path / "missing").as_uri())
    assert main(["data", "fetch", "--dest", str(dest)]) == 0
    assert "already" in capsys.readouterr().out


def test_run_imports_orders_and_says_what_it_left_out(tmp_path, capsys):
    csv = tmp_path / "orders.csv"
    csv.write_text(
        "order_id,sku,qty,created_at\nA,S0001,1,05:50\nB,S0002,1,06:10\nC,S0003,1,08:00\n",
        encoding="utf-8",
    )
    out = tmp_path / "r.json.gz"
    args = ["run", "--scenario", "data/scenarios/tiny-full.yaml", "--orders", str(csv)]
    assert main([*args, "-o", str(out)]) == 0
    said = capsys.readouterr().out.strip()
    assert said == (
        "2 orders from orders.csv: 1 from before the shift, waiting at 06:00; "
        "1 after the shift ends, left out"
    )
    assert read_log(out).header.params.orders_file.startswith("orders.csv#")


def test_run_refuses_a_bad_orders_file_with_the_row(tmp_path, capsys):
    csv = tmp_path / "orders.csv"
    csv.write_text(
        "order_id,sku,qty,created_at\nA,S0001,1,06:10\nB,S9999,1,06:10\n", encoding="utf-8"
    )
    args = ["run", "--scenario", "data/scenarios/tiny-full.yaml", "--orders", str(csv)]
    assert main([*args, "-o", str(tmp_path / "r.json.gz")]) == 2
    assert "orders.csv row 3, column sku" in capsys.readouterr().err


def test_run_refuses_orders_with_a_volume(tmp_path, capsys):
    csv = tmp_path / "orders.csv"
    csv.write_text("order_id,sku,qty,created_at\nA,S0001,1,06:10\n", encoding="utf-8")
    args = ["run", "--scenario", "data/scenarios/tiny-full.yaml", "--orders", str(csv)]
    assert main([*args, "--set", "orders=1.3", "-o", str(tmp_path / "r.json.gz")]) == 2
    assert "can't be scaled" in capsys.readouterr().err


def test_data_build_without_openpyxl_says_to_sync(tmp_path, monkeypatch, capsys):
    zipped = _workbook_zip(tmp_path)
    monkeypatch.setitem(sys.modules, "openpyxl", None)  # importing it now fails
    assert main(["data", "build", "--zip", str(zipped), "-o", str(tmp_path / "p.json")]) == 1
    assert "uv sync" in capsys.readouterr().err


def test_run_finds_a_scenario_by_name(tmp_path):
    out = tmp_path / "r.json.gz"
    assert main(["run", "--scenario", "tiny", "-o", str(out)]) == 0
    assert read_log(out).header.run.scenario == "tiny"


@pytest.mark.parametrize("name", ["nope", "data/scenarios/nope.yaml"])
def test_run_names_a_scenario_it_cannot_find(tmp_path, capsys, name):
    assert main(["run", "--scenario", name, "-o", str(tmp_path / "r.json.gz")]) == 2
    err = capsys.readouterr().err
    assert f"no scenario '{name}'" in err and "peak" in err


def test_set_scales_task_times_and_staffing(tmp_path):
    out = tmp_path / "r.json.gz"
    args = ["run", "--scenario", "tiny", "--set", "task_times=0.8", "--set", "staff=1.2"]
    assert main([*args, "-o", str(out)]) == 0
    params = read_log(out).header.params
    assert (params.task_time_pct, params.staff_pct) == (80, 120)


def test_set_refuses_staffing_out_of_range(tmp_path, capsys):
    args = ["run", "--scenario", "tiny", "--set", "staff=3", "-o", str(tmp_path / "r.json.gz")]
    assert main(args) == 2
    assert "staff must be between 0.5 and 2" in capsys.readouterr().err


def test_run_with_no_models_says_so_in_the_header(tmp_path):
    out = tmp_path / "r.json.gz"
    args = ["run", "--scenario", "tiny", "--policy", "swarmshift", "--models", "none"]
    assert main([*args, "-o", str(out)]) == 0
    params = json.loads(gzip.decompress(out.read_bytes()))["header"]["params"]
    assert params["models"] is None


def test_run_names_a_missing_model(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no models folder here
    scenario = Path(__file__).parents[1] / "data/scenarios/tiny.yaml"
    args = ["run", "--scenario", str(scenario), "--policy", "swarmshift", "--models", "anomaly"]
    assert main([*args, "-o", str(tmp_path / "r.json.gz")]) == 2
    assert "anomaly.npz" in capsys.readouterr().err
