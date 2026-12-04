<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/brand/swarmshift-light.svg">
    <img src="docs/brand/swarmshift-dark.svg" width="320" alt="Swarmshift">
  </picture>
</h1>

<p align="center">
  Colony rules and machine learning that coordinate pickers, trucks, aisles and space in a peak-week warehouse.
</p>

<p align="center">
  <img height="20px" src="https://ziadoua.github.io/m3-Markdown-Badges/badges/Python/python1.svg" alt="Python">
  <img height="20px" src="https://ziadoua.github.io/m3-Markdown-Badges/badges/FastAPI/fastapi1.svg" alt="FastAPI">
  <img height="20px" src="https://ziadoua.github.io/m3-Markdown-Badges/badges/ViteJS/vitejs1.svg" alt="Vite">
  <img height="20px" src="https://ziadoua.github.io/m3-Markdown-Badges/badges/Docker/docker1.svg" alt="Docker">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/figures/aisle-light.svg">
    <img src="docs/figures/aisle-dark.svg" width="720" alt="A cutaway pick aisle on a bench plate. One picker is stopped at a lit face in slot s02; the picker behind waits in s01 because the lane is single file; a third is held at the entry gate.">
  </picture>
</p>

> [!NOTE]
> This is the Round 2 prototype for the NEXUS '26 Ideathon (team Hotfixers), and it is being built now. Every number it produces comes from a simulation with synthetic data, not from a real warehouse, and none of it is a real-world saving.

**Prototype link:** not live yet. It goes here once the hosted deploys are switched on. It opens in a browser, and no login is needed.

## The problem

In peak weeks, supervisors in a mid-sized warehouse hand out tasks, pick waves and overflow slots by hand, from an older WMS and from memory. Pickers queue in crowded aisles while other staff and trucks stand idle, because nobody can see queues, crowding and free space at the same time.

## The idea

Swarmshift runs beside the WMS and makes three small decisions over and over, using rules borrowed from ant and honeybee colonies:

- **Who does what next.** A free worker takes the task class whose stimulus most exceeds their threshold, the rule ants and bees use to divide labour without a leader.
- **Who enters which aisle.** Each aisle has a soft cap, like Argentine ants holding back entry to a crowded trail. A picker headed for a full aisle visits a quieter one first.
- **Where overflow goes.** A larder-or-scatter rule weighs travel saved against crowding at one pick face.

Machine-learning models forecast the next 30 minutes of work, predict task times and flag odd scans. They tune the rules but never replace them, so the rules keep working when a model is switched off. We keep a model only where a test shows what it adds over the rules alone.

## How it works

The simulation now has every class of work in these figures: picks, replenishment, putaway, unloading, loading and cycle counts. Fig 5's driver's check works today, and so do the missed scans it exists for: on `peak` with 20% of scans missing and 15% of staff absent, it caught 10 pickers the data missed (seed 0). The [Status](#status) table says which parts work today.

**Aisles are single file.** Each aisle is a one-way lane of slots, one per bay, and a picker stopped at a face blocks everyone behind them (Fig 1). Blocking isn't a formula we chose. It comes out of the simulation, so the throughput curve and the best cap are results we measure.

**The dispatcher is a set of spring scales.** In Fig 2, from left to right, are pick, replenish, putaway and count. Each disc on a pan is a waiting task (the stimulus *s*), and each spring is a worker's threshold *θ*. A pan drops by P = s² / (s² + θ²), and the free worker is offered the class whose pan drops furthest.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/figures/dispatcher-light.svg">
    <img src="docs/figures/dispatcher-dark.svg" width="720" alt="Four spring scales, one per task class. Weight discs are waiting tasks; springs are thresholds. Replenish drops furthest (P 0.80) and is offered to the free worker W07; pick is next at 0.64.">
  </picture>
</p>

**The aisle cap is a gate with a dial.** The dial at each aisle's entry counts the pickers checked in, and the boom drops when the count reaches the cap k\* (3 in Fig 3). A picker whose next aisle is closed has their list re-sequenced so that aisle comes later. In Fig 3, W12 was headed for A03, which is full, so W12 visits A05 first. If no other aisle is left, the picker waits at the entry for up to T_hold and is then let in.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/figures/aisle-cap-light.svg">
    <img src="docs/figures/aisle-cap-dark.svg" width="720" alt="Three aisles with gates at their entries. A03 holds three pickers, its cap, so its dial reads 3 and its lit boom is down. A05 holds one picker and its boom is up. W12 was headed for A03; its list is re-sequenced to visit A05 first and A03 later.">
  </picture>
</p>

**Policies only see what the warehouse can see.** The simulation keeps two pictures of the floor: where everyone really is, and what the WMS exports (every 5 minutes) and the handheld scans report. Every policy decides from the reported picture only. That is what makes missing scans and late exports a real test.

In Fig 4, the bench is the real floor and the table behind it is the reported picture, with a peg where each picker last scanned. W14 walked into A01 without a check-in scan, so its peg is still at the depot and A01 reads 1 picker instead of 2. W07's peg is two bays behind W07. Task T41 was created at 10:02, and it waits in the hopper until the 10:05 export.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/figures/reported-light.svg">
    <img src="docs/figures/reported-dark.svg" width="720" alt="A floor model on a bench and, behind it, a plotting table with the same aisles at half scale. W14 is in aisle A01, but its lit peg is still at the depot because its check-in scan was missed, so A01 reads 1 of 2. W07's peg is two bays behind it. The table's clock reads 10:03, and task T41 waits in a hopper for the 10:05 export.">
  </picture>
</p>

**Trucks and pickers never share an aisle.** Under Swarmshift, a truck enters an aisle only when the aisle has no observed pickers, and the gate holds new pickers while the truck is there. The observed count can be wrong, so the driver still looks down the aisle before going in, as drivers do today. In Fig 5 the dial reads 0, but W14 is inside with a missed check-in scan. The truck waits, and a `safety_check` event records the picker the data missed, so the log counts how often the data alone would have got it wrong. The baselines keep today's mixed traffic.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/figures/driver-check-light.svg">
    <img src="docs/figures/driver-check-dark.svg" width="720" alt="A reach truck, R2, waits at the entry of aisle A03 with a pallet on its forks. The gate's dial reads 0 pickers, but W14, lit, is picking at the far end because its check-in scan was missed. The driver looks first and waits; the ticket on the console is the safety_check event.">
  </picture>
</p>

**Honest baselines.** Swarmshift runs against three other policies on the same seeds:
- FIFO: today's practice, with a fixed role per person and the oldest task first;
- greedy nearest-task;
- Hungarian assignment.

We report where Hungarian wins.

## Try it

**In a browser:** open the prototype link above. It needs no install or login.

**On your machine:** you need [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you).

```sh
git clone https://github.com/ravmax-rdl/swarmshift && cd swarmshift
uv sync
(cd web && bun install && bun run build)   # build the replay viewer once (needs bun)
uv run swarmshift demo
```

`demo` simulates one hour on a 2-aisle test floor with three FIFO pickers if `runs/` is empty. It then serves the replay viewer at http://127.0.0.1:8000 and opens it. A later release will ship the viewer already built, so reviewers won't need bun. Without the viewer, `demo` serves the API only and says so.

**Run your own scenario.** Under the replay, a form runs a new shift: choose a scenario, policy, seed and order volume (50–200% of the scenario's, so "30% more orders" is 130). The server simulates it, usually in a few seconds, and the viewer opens the new run. The hosted link has the same form.

Each run writes a self-contained event log: the layout, every move, wait, pick and assignment, and the KPIs. Other commands:

| Command | What it does |
| --- | --- |
| `swarmshift run --scenario … --policy fifo --seed N [--orders-pct 130] [--param k_star=2] [--set staff_absent=0.15] [--overrides o.yaml] -o out.json.gz` | Simulate one shift under `fifo`, `greedy`, `hungarian` or `swarmshift` and write its log (seeds 0–999, order volume 50–200%; `--param` overrides one of the policy's parameters; `--set` replaces the scenario's `staff_absent` or `scans_missing` share, 0 to 0.5, or its `orders`, 0.5 to 2; `--overrides` adds a YAML list of supervisor overrides) |
| `swarmshift serve [--runs runs] [--static web/dist] [--scenarios data/scenarios]` | Serve logs at `/api/runs`, new runs at `POST /api/runs`, and the viewer at `/` |
| `swarmshift log schema -o schema.json` | Write the log's JSON Schema; the viewer's types are generated from it |
| `swarmshift index --runs DIR` | List the runs in a folder as `index.json` |

The viewer can also open a log file you drop on the page, or `?log=<url>`.

## Status

| Part | State |
| --- | --- |
| Floor geometry, single-file lanes, FIFO policy, event log (schema v1.4.0), KPI counters, CLI | Working, covered by tests and three golden logs |
| Replay viewer (React and PixiJS): floor, playback, run picker, file drop | Working, with an end-to-end browser test |
| Local API, `serve` and `demo` | Working |
| CI on Linux and Windows; deploys to Cloudflare Pages and a Hugging Face Space | Written; deploys switch on once the accounts are set up |
| Greedy and Hungarian baselines; Swarmshift's aisle cap and dispatcher, with due times | Working, covered by tests; the viewer shows each aisle's gate |
| Docks, bulk reserve, overflow slots and the vehicle pool; replenishment, inbound unloading and putaway, outbound loading with truck cut-offs, the cycle-count sweep | Working on the `tiny-full` and `peak` scenarios; the viewer draws vehicles and riders |
| Time separation, the driver's check and back-out (Swarmshift only) | Working; tests check that trucks and pickers never share an aisle under Swarmshift |
| Scans and what the system learns from them, wrong stock records and the counts that fix them, duplicate scans and count mismatches, breakdowns, absences, breaks, temporary staff and supervisor overrides | Working, with every fault at its bound tested under each policy; the viewer shows breaks, searches, down vehicles and absences |
| The other five scenarios, order data and volume calibration; the overflow placer and the reserve pool | Next |
| Running a new scenario from the viewer (`POST /api/runs`, a run form, order volume) | Working locally, with API and browser tests; hosted once the deploys are on |
| Forecaster, task-time model, scan anomaly detector, Optuna tuning; each kept only if a test shows a gain | 5–8 Dec |
| Test results for a normal and a stress scenario against FIFO | 8 Dec |

The full design is in [`docs/superpowers/specs`](docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md).

## Repository layout

```
src/swarmshift/   Python package: floor, sim, observe, policies, kpi, log, cli
data/             layouts, scenarios and labelled assumptions (assumptions.yaml)
web/              replay viewer (bun, Vite, React, TypeScript, PixiJS)
tests/            pytest suite, including golden logs in tests/golden/
docs/             design spec, implementation plans, the figures in this README, and the logo in docs/brand/
```

## Development

```sh
uv run pytest                                   # Python tests
uv run pytest -m slow                           # a full peak shift under each policy (about 20 s)
uv run ruff check && uv run ruff format --check
cd web && bun install && bun test tests && bun run typecheck
bunx playwright install chromium-headless-shell && bun run build && bun run e2e   # browser test
```

If you change the simulation on purpose, regenerate the golden logs with `UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py` and say why in the commit. Commits follow `type(scope): description`.

The figures are built with one script each in `docs/figures/`: `node docs/figures/aisle.mjs`, then `dispatcher.mjs`, `aisle-cap.mjs`, `reported.mjs` and `driver-check.mjs`. Each writes a dark and a light SVG with the rounded corners built in. Figs 3–5 also take `--audit`, which checks the paint order from the geometry and that every part rests on another, and `--check <dir>`, which writes pages for anatomy's line check (`scripts/lines.mjs`).

The logo files in `docs/brand/` come from the team's Figma file. The viewer uses copies in `web/public/` (`logo.svg` and `favicon.svg`), so update both when the logo changes.

## Data and third-party material

- **Data:** synthetic layouts and staffing, labelled as assumptions in `data/`. Later sprints add order demand from [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) (CC BY 4.0) and peak profiles from the Central Bank of Sri Lanka's Monthly Economic Indicators. No real worker data is used.
- **Libraries:** SimPy, NumPy, SciPy, pydantic, FastAPI, React, PixiJS, Vite, and json-schema-to-typescript.
- **Figures:** drawn with the isometric kit from [anatomy](https://github.com/wheresryan22/anatomy) (MIT), vendored in `docs/figures/kit/` with its licence.
- **Badges:** [m3 Markdown Badges](https://github.com/ziadOUA/m3-Markdown-Badges).
- **AI tools:** we used Claude (Anthropic) to help design and write the code and documents. We review and test everything it produces.

## License

[Apache-2.0](LICENSE). The names "Swarmshift" and "Hotfixers" and the Swarmshift logo are not licensed; see [NOTICE](NOTICE).
