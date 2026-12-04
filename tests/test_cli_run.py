import json
import os
import subprocess
import sys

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
