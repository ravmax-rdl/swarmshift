"""`swarmshift refresh`: the steps in order, the README block and the check (spec §5.6)."""

import shutil
from pathlib import Path

import pytest

from swarmshift import cli
from swarmshift.grid import refresh
from swarmshift.grid.readme import render_readme
from swarmshift.grid.refresh import END, START, paste_readme, problems, readme_block

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


def readme(tmp_path: Path, block: str = "old\n") -> Path:
    path = tmp_path / "README.md"
    path.write_text(f"# Title\n\n{START}\n{block}{END}\n\n## After\n", encoding="utf-8")
    return path


def test_paste_readme_replaces_only_the_block(tmp_path):
    path = readme(tmp_path)
    assert paste_readme(path, "## Results\n\nnew\n")
    text = path.read_text(encoding="utf-8")
    assert text == f"# Title\n\n{START}\n## Results\n\nnew\n{END}\n\n## After\n"
    assert readme_block(text) == "## Results\n\nnew\n"
    assert not paste_readme(path, "## Results\n\nnew\n")  # the same block changes nothing


def test_paste_readme_refuses_a_readme_without_markers(tmp_path):
    path = tmp_path / "README.md"
    path.write_text("# Title\n", encoding="utf-8")
    with pytest.raises(ValueError, match="results:start"):
        paste_readme(path, "x\n")
    assert path.read_text(encoding="utf-8") == "# Title\n"


def test_problems_names_a_missing_summary(tmp_path):
    shutil.copyfile(RESULTS / "summary.json", tmp_path / "summary.json")
    found = problems(tmp_path, readme(tmp_path), ROOT / "models")
    assert found == [f"{tmp_path / 'sensitivity.json'}: No such file or directory"]


def test_problems_finds_a_readme_that_differs(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh, "stale_runs", lambda *a, **k: [])
    found = problems(RESULTS, readme(tmp_path), ROOT / "models")
    assert found == [
        f"{tmp_path / 'README.md'}: the Results block differs from `swarmshift report --readme`"
    ]


@pytest.fixture
def fake_steps(tmp_path, monkeypatch):
    """Grid, keep and tune that record their arguments; each grid copies the committed
    summary in place of running, so the rest of the refresh has real files to work on."""
    calls = []

    def grid(args):
        calls.append(f"grid {args.suite}")
        name = refresh.RESULT_FILES[args.suite]
        args.runs.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RESULTS / name, args.runs / name)
        return 0

    monkeypatch.setattr(cli, "_cmd_grid", grid)
    monkeypatch.setattr(cli, "_cmd_keep", lambda args: calls.append(f"keep {args.summary}") or 0)
    monkeypatch.setattr(cli, "_cmd_tune", lambda args: calls.append("tune") or 0)
    monkeypatch.setattr(refresh, "stale_runs", lambda *a, **k: [])
    monkeypatch.chdir(ROOT)  # the models' verdicts and the scenarios
    return calls


def refresh_argv(tmp_path: Path, *extra: str) -> list[str]:
    return [
        "refresh",
        "--runs",
        str(tmp_path / "runs"),
        "--results",
        str(tmp_path / "results"),
        "--readme",
        str(tmp_path / "README.md"),
        "--no-notebook",
        "--workers",
        "2",
        *extra,
    ]


def test_refresh_runs_the_steps_in_order_and_pastes_the_block(tmp_path, fake_steps, capsys):
    path = readme(tmp_path)
    assert cli.main(refresh_argv(tmp_path)) == 0
    ablation = tmp_path / "runs" / "ablation.json"
    assert fake_steps == ["grid ablation", f"keep {ablation}", "grid main", "grid sensitivity"]
    for name in refresh.RESULT_FILES.values():
        assert (tmp_path / "results" / name).read_bytes() == (RESULTS / name).read_bytes()
    loaded = refresh.load_results(tmp_path / "results")
    verdicts = cli_verdicts()
    expected = render_readme(loaded["main"], loaded["sensitivity"], loaded["ablation"], verdicts)
    assert readme_block(path.read_text(encoding="utf-8")) == expected
    assert "are current" in capsys.readouterr().out


def cli_verdicts():
    from swarmshift.ml.store import read_manifest

    return read_manifest(ROOT / "models").get("verdicts")


def test_refresh_tunes_first_only_when_asked(tmp_path, fake_steps):
    readme(tmp_path)
    assert cli.main(refresh_argv(tmp_path, "--tune")) == 0
    assert fake_steps[:2] == ["tune", "grid ablation"]


def test_a_failed_step_stops_the_refresh(tmp_path, fake_steps, monkeypatch, capsys):
    path = readme(tmp_path)
    monkeypatch.setattr(cli, "_cmd_keep", lambda args: 1)
    assert cli.main(refresh_argv(tmp_path)) == 2
    assert "keep failed (exit 1)" in capsys.readouterr().err
    assert not (tmp_path / "results").exists()
    assert readme_block(path.read_text(encoding="utf-8")) == "old\n"


def test_refresh_check_fails_on_stale_results(tmp_path, fake_steps, monkeypatch, capsys):
    readme(tmp_path)
    monkeypatch.setattr(refresh, "stale_runs", lambda summary, **k: [summary.runs[0].id])
    argv = [
        "refresh",
        "--check",
        "--results",
        str(RESULTS),
        "--readme",
        str(tmp_path / "README.md"),
    ]
    assert cli.main(argv) == 1
    err = capsys.readouterr().err
    assert "stale: summary.json: 1 runs stale" in err
    assert fake_steps == []  # --check runs nothing
