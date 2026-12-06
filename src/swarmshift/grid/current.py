"""Whether a committed summary is current (spec §5.6).

Each run in a summary recorded its params hash: the policy, seed, parameters, models and
every input file. A run is stale when the suite would no longer make it, or when the hash
its spec gives now differs. That catches a changed scenario, layout, assumption, parameter
or model; a code change that alters behaviour shows in the golden logs instead.
"""

from __future__ import annotations

from pathlib import Path

from swarmshift.grid.runner import spec_for
from swarmshift.grid.suites import suite_runs
from swarmshift.grid.summary import GridSummary
from swarmshift.ml.store import MODELS_DIR, load_models
from swarmshift.sim.engine import params_hash
from swarmshift.sim.scenario import SCENARIOS


def stale_runs(
    summary: GridSummary, scenarios_dir: Path = SCENARIOS, models_dir: Path = MODELS_DIR
) -> list[str]:
    """The ids of the summary's runs that the current data, parameters and models would
    not make the same way, in the summary's order."""
    seeds = sorted({r.seed for r in summary.runs})
    plan = {(g.scenario, g.variant, g.policy, g.seed): g for g in suite_runs(summary.suite, seeds)}
    stale = []
    for row in summary.runs:
        run = plan.get((row.scenario, row.variant, row.policy, row.seed))
        if run is None:
            stale.append(row.id)
            continue
        spec = spec_for(run, scenarios_dir)
        models = load_models(spec.models, spec.policy, models_dir, load=False)
        if params_hash(spec, models) != row.params_hash:
            stale.append(row.id)
    return stale
