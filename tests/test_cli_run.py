import json
import os
import subprocess
import sys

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
    assert json.loads(out.read_text())["title"] == "RunLog"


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
    entries = json.loads((tmp_path / "index.json").read_text())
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
        ("staff=0.1", "unknown --set key 'staff'; known keys: orders, scans_missing, staff_absent"),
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
    path.write_text('- {t: "06:20", type: reassign, task: T0030, worker: W01}\n')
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
        path.write_text(text)
        assert main(args) == 2
        assert message in capsys.readouterr().err and not out.exists()
    path.unlink()
    assert main(args) == 2 and f"--overrides {path}" in capsys.readouterr().err
