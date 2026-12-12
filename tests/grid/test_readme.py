"""The README's Results section, from the three committed summaries (spec §5.6, §5.12)."""

from swarmshift.cli import main
from swarmshift.grid.metrics import METRICS
from swarmshift.grid.readme import render_readme
from swarmshift.grid.summary import RunRow, dump_summary, summarize

MAIN = "swarmshift grid --suite main"
SENSITIVITY = "swarmshift grid --suite sensitivity"
ABLATION = "swarmshift grid --suite ablation"
FIFO = dict(idle_min=100.0, blocked_min=50.0, on_time_share=0.5, wrong_location_picks=10)
OURS = dict(idle_min=70.0, blocked_min=40.0, on_time_share=0.6, wrong_location_picks=4)
HUNGARIAN = dict(idle_min=80.0, blocked_min=30.0, on_time_share=0.55, wrong_location_picks=10)


def row(suite, scenario, variant, policy, seed, **values):
    metrics = dict.fromkeys(METRICS)
    metrics.update(values)
    return RunRow(
        id=f"{scenario}-{variant}-{policy}-{seed}",
        suite=suite,
        scenario=scenario,
        variant=variant,
        policy=policy,
        seed=seed,
        params_hash="0" * 16,
        metrics=metrics,
    )


def suite_rows(suite, scenarios, variants, policies):
    kpis = {"fifo": FIFO, "swarmshift": OURS, "hungarian": HUNGARIAN}
    return [
        row(suite, s, v, p, seed, **kpis[p], blocked_share=0.07)
        for s in scenarios
        for v in variants
        for p in policies
        for seed in (0, 1)
    ]


def summaries():
    main_ = summarize(
        "main", MAIN, suite_rows("main", ("normal", "peak", "spike"), ("base",), kpis_of())
    )
    settings = ("task_times_80", "task_times_120", "staff_80", "staff_120")
    sensitivity = summarize(
        "sensitivity", SENSITIVITY, suite_rows("sensitivity", ("peak",), settings, kpis_of())
    )
    ablation_variants = ("no_anomaly", "no_forecaster", "no_task_times", "untuned", "rules_only")
    rows = suite_rows("ablation", ("peak",), ("base",), ("fifo", "swarmshift"))
    rows += suite_rows("ablation", ("peak",), ablation_variants, ("swarmshift",))
    return main_, sensitivity, summarize("ablation", ABLATION, rows)


def kpis_of():
    return ("fifo", "hungarian", "swarmshift")


def test_readme_section_order_and_commands():
    text = render_readme(*summaries(), verdicts=None)
    heads = [
        "## Results",
        "### The brief's two test scenarios",
        "### Targets on peak",
        "### Every scenario and policy",
        "### Sensitivity check",
        "### What each model adds",
    ]
    places = [text.index(h) for h in heads]
    assert places == sorted(places)
    assert "real-world saving" in text[: places[1]]
    for command in (MAIN, SENSITIVITY, ABLATION):
        assert f"Reproduce: `{command}`" in text
    assert "#### Normal conditions, `normal`" in text


def test_readme_table_has_every_scenario_and_policy():
    text = render_readme(*summaries(), verdicts=None)
    head = (
        "| Scenario | Policy | Idle while work waits (KPI 1), min | Blocked in aisles (KPI 2), "
        "min | Orders on their truck (KPI 3), % | Wrong-location picks (KPI 4) |"
    )
    assert head in text
    assert "| peak | hungarian | 80.0 ± 0.0 | 30.0 ± 0.0 | 55.0 ± 0.0 | 10.0 ± 0.0 |" in text
    assert "| spike | swarmshift | 70.0 ± 0.0 | 40.0 ± 0.0 | 60.0 ± 0.0 | 4.0 ± 0.0 |" in text


def test_readme_says_where_hungarian_beats_swarmshift():
    text = render_readme(*summaries(), verdicts=None)
    assert "Hungarian assignment beats Swarmshift's mean on blocked in aisles (KPI 2) in " in text
    assert "normal, peak and spike." in text


def test_readme_sensitivity_has_each_setting():
    text = render_readme(*summaries(), verdicts=None)
    assert "| task times 80% | swarmshift | 70.0 ± 0.0 |" in text
    assert "| staffing 120% | fifo | 100.0 ± 0.0 |" in text


def test_readme_quotes_the_verdicts():
    verdicts = {"anomaly": {"kept": False, "reason": "dropped: no headline KPI better on 2 of 2"}}
    text = render_readme(*summaries(), verdicts=verdicts)
    assert "dropped: no headline KPI better on 2 of 2" in text


def write(folder, which=("summary", "sensitivity", "ablation")):
    folder.mkdir(exist_ok=True)
    for name, summary in zip(("summary", "sensitivity", "ablation"), summaries(), strict=True):
        if name in which:
            (folder / f"{name}.json").write_text(dump_summary(summary), encoding="utf-8")


def test_report_readme_prints_the_section(tmp_path, capsys):
    write(tmp_path / "results")
    assert main(["report", "--readme", str(tmp_path / "results")]) == 0
    assert capsys.readouterr().out.startswith("## Results\n")


def test_report_readme_refuses_a_missing_summary(tmp_path, capsys):
    write(tmp_path / "results", which=("summary", "ablation"))
    assert main(["report", "--readme", str(tmp_path / "results")]) == 2
    assert "sensitivity.json" in capsys.readouterr().err


def test_report_needs_a_file_or_a_folder(capsys):
    assert main(["report"]) == 2
    assert "give a summary file, or --readme" in capsys.readouterr().err
