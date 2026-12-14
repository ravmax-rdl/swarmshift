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

**Prototype link:** <https://swarmshift.pages.dev>. It opens in a browser, and no login is needed. The first new run can take about a minute while the free server wakes; the precomputed runs play straight away.

## The problem

In peak weeks, supervisors in a mid-sized warehouse hand out tasks, pick waves and overflow slots by hand, from an older WMS and from memory. Pickers queue in crowded aisles while other staff and trucks stand idle, because nobody can see queues, crowding and free space at the same time.

## The idea

Swarmshift runs beside the WMS and makes three small decisions over and over, using rules borrowed from ant and honeybee colonies:

- **Who does what next.** A free worker takes the task class whose stimulus most exceeds their threshold, the rule ants and bees use to divide labour without a leader.
- **Who enters which aisle.** Each aisle has a soft cap, like Argentine ants holding back entry to a crowded trail. A picker headed for a full aisle visits a quieter one first.
- **Where overflow goes.** A larder-or-scatter rule weighs travel saved against crowding at one pick face.

Machine-learning models forecast the next 30 minutes of work, predict task times and flag odd scans. They tune the rules but never replace them, so the rules keep working when a model is switched off. We keep a model only where a test shows what it adds over the rules alone.

## How it works

The simulation now has every class of work in these figures: picks, replenishment, putaway, unloading, loading and cycle counts. Fig 5's driver's check works today, and so do the missed scans it exists for: on `scans20`, where 20% of scans go missing, it caught 12 pickers the data missed (seed 0). The [Status](#status) table says which parts work today.

**Aisles are single file.** Each aisle is a one-way lane of slots, one per bay, and a picker stopped at a face blocks everyone behind them (Fig 1). Blocking isn't a formula we chose. It comes out of the simulation, so the throughput curve and the best cap are results we measure.

**The dispatcher is a set of spring scales.** In Fig 2, from left to right, are pick, replenish, putaway and count. Each disc on a pan is a waiting task (the stimulus *s*), and each spring is a worker's threshold *θ*. A pan drops by P = s² / (s² + θ²), and the free worker is offered the class whose pan drops furthest.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/figures/dispatcher-light.svg">
    <img src="docs/figures/dispatcher-dark.svg" width="720" alt="Four spring scales, one per task class. Weight discs are waiting tasks; springs are thresholds. Replenish drops furthest (P 0.80) and is offered to the free worker W07; pick is next at 0.64.">
  </picture>
</p>

**The aisle cap is a gate with a dial.** The dial at each aisle's entry counts the pickers checked in, and the boom drops when the count reaches the cap k\* (3 in Fig 3; runs use 2 unless the tuning is kept). A picker whose next aisle is closed has their list re-sequenced so that aisle comes later. In Fig 3, W12 was headed for A03, which is full, so W12 visits A05 first. A picker held at an entry, because the gate closed on the way or a truck is working the aisle, goes on to an open aisle left on their list and comes back later, at most once per aisle. With no other aisle left, a picker at a closed gate waits for up to T_hold (none by default) and goes in, and a picker at a truck waits until it leaves.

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

**Trucks and pickers never share an aisle.** Under Swarmshift, a truck enters an aisle only when the aisle has no observed pickers, and the gate holds new pickers while the truck is there. The observed count can be wrong, so the driver still looks down the aisle before going in, as drivers do today. In Fig 5 the dial reads 0, but W14 is inside with a missed check-in scan. The truck waits, and a `safety_check` event records the picker the data missed, so the log counts how often the data alone would have got it wrong. It works the other way too. After a lost check-out the data can still count a picker who has left, and if the driver finds the aisle empty, they say so and the system drops the stale record instead of holding the truck. The baselines keep today's mixed traffic.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="docs/figures/driver-check-light.svg">
    <img src="docs/figures/driver-check-dark.svg" width="720" alt="A reach truck, R2, waits at the entry of aisle A03 with a pallet on its forks. The gate's dial reads 0 pickers, but W14, lit, is picking at the far end because its check-in scan was missed. The driver looks first and waits; the ticket on the console is the safety_check event.">
  </picture>
</p>

**Pick lists follow what the scans show.** Some SKUs are not where the records say. When a scan shows one at another face, Swarmshift notes the face as a hint and queues a count there. It also hints the SKU the records placed at that face to the face the first one left, since in this simulation wrong records are swapped pairs; on a real floor that guess holds only for swaps. A picker's list is a handheld list, not a printout: each time they set off for an aisle, every line still owed goes to the face the system knows now. The baselines pick from the list as printed.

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

If `runs/` is empty, `demo` first runs the peak day and the 20%-missing-scans day under all four policies at seed 0 (8 runs, about 25 s on 4 cores), with their `summary.json`. It then serves the replay viewer at http://127.0.0.1:8000 and opens it. A later release will ship the viewer already built, so reviewers won't need bun. Without the viewer, `demo` serves the API only and says so.

**Run your own scenario.** Under the replay, a form runs a new shift: choose a scenario, policy, seed and order volume (50–200% of the scenario's, so "30% more orders" is 130). The server simulates it, usually in a few seconds, and the viewer opens the new run. The hosted link has the same form.

Each run writes a self-contained event log: the layout, every move, wait, pick and assignment, and the KPIs. Other commands:

| Command | What it does |
| --- | --- |
| `swarmshift run --scenario peak --policy fifo --seed N [--orders-pct 130] [--param k_star=2] [--set staff_absent=0.15] [--overrides o.yaml] -o out.json.gz` | Simulate one shift under `fifo`, `greedy`, `hungarian` or `swarmshift` and write its log (`--scenario` takes a name in `data/scenarios` or a file; seeds 0 to 999, order volume 50 to 200%; `--param` overrides one of the policy's parameters; `--set` replaces the scenario's `staff_absent` or `scans_missing` share, 0 to 0.5, or its `orders`, `task_times` or `staff`, 0.5 to 2; `--overrides` adds a YAML list of supervisor overrides; `--orders o.csv [--locations l.csv]` replaces the generated orders with a WMS export, see [Data](#data); `--models` picks the trained models: `kept` (the default), `none`, or a comma list of `forecaster`, `task_times`, `anomaly` and `tuned`) |
| `swarmshift serve [--runs runs] [--static web/dist] [--scenarios data/scenarios]` | Serve logs at `/api/runs`, new runs at `POST /api/runs`, and the viewer at `/` |
| `swarmshift grid [--suite main\|sensitivity\|ablation] [--runs runs] [--seeds 0-9] [--workers N]` | Run the 240-run grid (six scenarios, four policies, seeds 0 to 9) in parallel into `summary.json`, with the 24 seed-0 logs and `index.json`; `--suite sensitivity` runs the 120-run sensitivity check into `sensitivity.json`, and `--suite ablation` the 420-run ablation into `ablation.json` (Swarmshift with all four models, with each switched off in turn, and with none); `--scenario` and `--policy` narrow it |
| `swarmshift train [--seeds 100-149] [--workers N]` | Rebuild the forecaster, the task-time model and the anomaly detector from FIFO runs on the training seeds, test each against its simpler alternative on seeds 0 to 9, measure flow against density on `peak`, and write it all to `models/` |
| `swarmshift tune [--trials 200] [--seeds 120-127] [--check-seeds 102-111]` | Search Swarmshift's parameters with Optuna against FIFO, with the defaults as the first trial, and check the best on seeds the search never saw |
| `swarmshift keep runs/ablation.json` | Keep each model that passed its offline test, won on 8 of 10 test seeds on one KPI in the ablation and lost on 8 of 10 on none, and write the verdicts to `models/models.json` |
| `swarmshift report FILE [--wage-lkr X]` | Print a grid summary's tables in markdown: mean ± sd (min to max) over seeds, each policy against FIFO, the targets, and the command that reproduces each table. The main suite's report opens with the brief's two test scenarios and their four fields; the ablation's, with what each model adds and its verdict. `--wage-lkr` prices overtime as a labelled assumption |
| `swarmshift report --readme results` | Print this README's [Results](#results) section from the three summaries in `results/` |
| `swarmshift refresh [--tune] [--workers N] [--check]` | Rerun the results in one go: the ablation, `keep`, the main and sensitivity grids, the summaries copied into `results/`, this README's Results section and the notebook, then check them all against the current inputs; `--tune` retunes first (hours), and `--check` only checks |
| `swarmshift log schema [--summary] -o schema.json` | Write the log's JSON Schema, or with `--summary` the grid summary's; the viewer's types are generated from them |
| `swarmshift index --runs DIR` | List the runs in a folder as `index.json` |
| `swarmshift data fetch`, then `swarmshift data build` | Download UCI Online Retail II and rebuild the demand profile from it |

The viewer can also open a log file you drop on the page, or `?log=<url>`.

**What the viewer shows.**
- **Replay:** the floor from above. Aisles turn amber at Swarmshift's cap (2 people unless tuned) and red past it, gates show green, red or amber, and waiting tasks, trucks at the docks and overflow placements are marked. Above the floor, the KPIs so far. Click a worker, or pick one, for the reason card: why they got their task, from the scores the policy logged, with Swarmshift's threshold curves. The override cards list the supervisor's overrides, applied or rejected with the reason.
- **Two runs on one clock:** `?run=peak-fifo-0&vs=peak-swarmshift-0`, or "Compare with" above the floor.
- **Try another call:** with the run server up, pause, then drag a waiting task onto a worker, or a vehicle onto a dock. The server simulates the rest of the shift with that override, and the branch plays beside the original.
- **KPI board** (`?view=board`): every scenario and policy from `summary.json`, against FIFO on the same seeds, labelled "in simulation, synthetic data".
- **Models:** a run with the forecaster shows its forecast for each class of work above the floor, beside the last hour's average and what arrived. A run with the anomaly detector lists its flagged scans and rings each flagged face on the floor. The models card gives each model's offline test and whether it was kept.
- **Director mode** (`?scene=N`) plays the video's scenes the same way every time: 1 FIFO at the peak, 2 FIFO beside Swarmshift with a reason card, 3 the aisle cap closing a gate, with the measured flow against density, 4 a reach-truck breakdown with scans missing and the first flagged scan, 5 what the kept models show (the forecast strip with the forecaster, the flagged scans with the detector) and the models card, shown only if a model was kept, 6 the KPI board, 7 the driver's check catching a picker the scans missed, 8 the 40-aisle floor. Scenes 4 and 8 need runs outside the grid, and say how to make them.

<!-- results:start -->
## Results

Every figure here comes from the simulation, on synthetic data, so none is a real-world saving. Each is the mean ± standard deviation over test seeds 0 to 9, which no model trained or tuned on, and the command under each table reproduces it. `swarmshift report` prints the full tables, with ranges and every other metric.

### The brief's two test scenarios

Swarmshift against FIFO on the same seeds, mean ± standard deviation. In simulation, synthetic data.

#### Normal conditions, `normal`

| Field | normal |
| --- | --- |
| Input | `normal`: the 20-aisle scenario warehouse, 06:00 for 8 hours; 16 pickers, 2 counters, 6 reach-truck drivers and 4 forklift drivers; orders shaped on UCI's Online Retail II data at 334 order lines an hour; 18 pallets on each inbound truck, every 60 minutes from 06:30 to 12:30; 5% of SKUs recorded at the wrong face; seeds 0 to 9. Every speed, time and rate is in `data/assumptions.yaml`, labelled with its source or as an assumption. |
| Baseline | FIFO, today's practice (a fixed role per person, the oldest task first), run on the same scenario and the same seeds. |
| Result | Idle while work waits (KPI 1): 3066.3 ± 151.9 min against FIFO's 3462.9 ± 143.3 min, -11.5%, better on 10 of 10 seeds<br>Blocked in aisles (KPI 2): 294.8 ± 32.3 min against FIFO's 417.6 ± 34.6 min, -29.4%, better on 10 of 10 seeds<br>Orders on their truck (KPI 3): 100.0 ± 0.0% against FIFO's 98.6 ± 2.6%, +1.4 pts, better on 5 of 10 seeds<br>Wrong-location picks (KPI 4): 63.6 ± 6.0 against FIFO's 119.8 ± 17.2, -46.9%, better on 10 of 10 seeds |
| Metric | The proposal's four KPIs, measured on the true state in simulation, not on what the WMS saw. Idle while work waits: minutes people and vehicles sat free while work they could do waited. Blocked: minutes movers wanted to move along their route and could not, gate holds included. On their truck: the share of the shift's orders loaded before their truck left. Wrong-location picks: pick visits to a face the SKU is not at. Each is the mean ± standard deviation over the seeds, with how many seeds Swarmshift beat FIFO's run on the same seed. Limits: task times and speeds are assumed, demand is synthetic though shaped on real orders, and it is one 8-hour shift on a modelled floor, so no figure is a real-world saving. |

#### Stress: an order surge, `spike`

| Field | spike |
| --- | --- |
| Input | `spike`: the 20-aisle scenario warehouse, 06:00 for 8 hours; 22 pickers, 2 counters, 6 reach-truck drivers and 4 forklift drivers; orders shaped on UCI's Online Retail II data at 912 order lines an hour, +60% for 60 minutes from 10:30; 20 pallets on each inbound truck, every 60 minutes from 06:30 to 12:30; 5% of SKUs recorded at the wrong face; seeds 0 to 9. Every speed, time and rate is in `data/assumptions.yaml`, labelled with its source or as an assumption. |
| Baseline | FIFO, today's practice (a fixed role per person, the oldest task first), run on the same scenario and the same seeds. |
| Result | Idle while work waits (KPI 1): 2879.4 ± 172.4 min against FIFO's 3623.1 ± 143.1 min, -20.5%, better on 10 of 10 seeds<br>Blocked in aisles (KPI 2): 584.4 ± 44.7 min against FIFO's 885.0 ± 66.6 min, -34.0%, better on 10 of 10 seeds<br>Orders on their truck (KPI 3): 57.5 ± 2.9% against FIFO's 49.5 ± 3.8%, +8.0 pts, better on 10 of 10 seeds<br>Wrong-location picks (KPI 4): 83.1 ± 6.0 against FIFO's 183.9 ± 19.8, -54.8%, better on 10 of 10 seeds |
| Metric | The proposal's four KPIs, measured on the true state in simulation, not on what the WMS saw. Idle while work waits: minutes people and vehicles sat free while work they could do waited. Blocked: minutes movers wanted to move along their route and could not, gate holds included. On their truck: the share of the shift's orders loaded before their truck left. Wrong-location picks: pick visits to a face the SKU is not at. Each is the mean ± standard deviation over the seeds, with how many seeds Swarmshift beat FIFO's run on the same seed. Limits: task times and speeds are assumed, demand is synthetic though shaped on real orders, and it is one 8-hour shift on a modelled floor, so no figure is a real-world saving. |

Reproduce: `swarmshift grid --suite main --seeds 0-9`

### Targets on peak

| KPI | Goal | Measured | Seeds better | Met |
| --- | --- | --- | --- | --- |
| Idle while work waits (KPI 1) | -20% | -20.1% | 10 of 10 | yes |
| Blocked in aisles (KPI 2) | -30% | -33.7% | 10 of 10 | yes |
| Orders on their truck (KPI 3) | +5 pts | +8.8 pts | 10 of 10 | yes |
| Wrong-location picks (KPI 4) | -50% | -54.8% | 10 of 10 | yes |

FIFO's blocked share of time on foot on peak is 7.4% (mean over 10 seeds, 6.7% to 8.6%). Gue, Meller and Skufca (2006) report 2 to 11% for pickers in narrow aisles; this is inside that range.

Reproduce: `swarmshift grid --suite main --seeds 0-9`

### Every scenario and policy

| Scenario | Policy | Idle while work waits (KPI 1), min | Blocked in aisles (KPI 2), min | Orders on their truck (KPI 3), % | Wrong-location picks (KPI 4) |
| --- | --- | --- | --- | --- | --- |
| normal | fifo | 3462.9 ± 143.3 | 417.6 ± 34.6 | 98.6 ± 2.6 | 119.8 ± 17.2 |
| normal | greedy | 3139.7 ± 205.8 | 385.2 ± 41.7 | 99.6 ± 1.2 | 121.3 ± 17.2 |
| normal | hungarian | 3136.2 ± 183.5 | 391.6 ± 40.7 | 99.4 ± 1.1 | 121.1 ± 17.3 |
| normal | swarmshift | 3066.3 ± 151.9 | 294.8 ± 32.3 | 100.0 ± 0.0 | 63.6 ± 6.0 |
| peak | fifo | 3623.1 ± 143.1 | 885.0 ± 66.6 | 55.4 ± 4.4 | 183.9 ± 19.8 |
| peak | greedy | 2963.6 ± 188.1 | 942.5 ± 68.7 | 61.6 ± 3.2 | 214.2 ± 20.7 |
| peak | hungarian | 3135.2 ± 153.2 | 844.2 ± 79.9 | 73.2 ± 2.8 | 189.4 ± 20.8 |
| peak | swarmshift | 2896.7 ± 217.3 | 586.7 ± 40.6 | 64.2 ± 3.0 | 83.2 ± 6.3 |
| absent15 | fifo | 3293.2 ± 173.3 | 611.0 ± 79.2 | 46.0 ± 6.7 | 163.9 ± 20.4 |
| absent15 | greedy | 2784.2 ± 222.3 | 672.1 ± 63.3 | 54.9 ± 4.0 | 186.1 ± 15.9 |
| absent15 | hungarian | 2950.3 ± 144.5 | 601.8 ± 92.3 | 67.7 ± 3.3 | 161.0 ± 16.0 |
| absent15 | swarmshift | 2761.5 ± 192.1 | 421.5 ± 45.0 | 55.0 ± 6.2 | 80.9 ± 5.9 |
| scans20 | fifo | 3869.3 ± 159.2 | 797.6 ± 87.3 | 53.2 ± 4.9 | 182.6 ± 18.2 |
| scans20 | greedy | 3194.7 ± 177.5 | 926.9 ± 95.8 | 60.1 ± 3.0 | 211.5 ± 20.8 |
| scans20 | hungarian | 3573.1 ± 170.3 | 758.7 ± 67.3 | 71.5 ± 2.8 | 182.7 ± 19.3 |
| scans20 | swarmshift | 3213.3 ± 175.6 | 587.4 ± 43.7 | 61.5 ± 3.3 | 94.4 ± 6.8 |
| spike | fifo | 3623.1 ± 143.1 | 885.0 ± 66.6 | 49.5 ± 3.8 | 183.9 ± 19.8 |
| spike | greedy | 2970.8 ± 166.9 | 951.1 ± 88.0 | 56.4 ± 3.3 | 213.9 ± 20.6 |
| spike | hungarian | 3173.7 ± 181.6 | 819.2 ± 68.7 | 69.4 ± 3.2 | 187.7 ± 18.3 |
| spike | swarmshift | 2879.4 ± 172.4 | 584.4 ± 44.7 | 57.5 ± 2.9 | 83.1 ± 6.0 |
| breakdown | fifo | 3526.7 ± 138.5 | 889.0 ± 64.5 | 55.4 ± 4.2 | 183.9 ± 19.8 |
| breakdown | greedy | 2827.1 ± 173.4 | 945.8 ± 89.4 | 61.7 ± 3.3 | 214.3 ± 19.6 |
| breakdown | hungarian | 3037.6 ± 212.9 | 846.6 ± 97.1 | 73.2 ± 3.0 | 189.0 ± 20.9 |
| breakdown | swarmshift | 2777.2 ± 217.5 | 586.7 ± 40.6 | 64.2 ± 3.0 | 83.2 ± 6.3 |

Hungarian assignment beats Swarmshift's mean on orders on their truck (KPI 3) in peak, absent15, scans20, spike and breakdown.

Reproduce: `swarmshift grid --suite main --seeds 0-9`

### Sensitivity check

Peak with the assumed task times, and then the staffing, at 80% and 120%: does the comparison hold when the assumptions are off?

| Setting | Policy | Idle while work waits (KPI 1), min | Blocked in aisles (KPI 2), min | Orders on their truck (KPI 3), % | Wrong-location picks (KPI 4) |
| --- | --- | --- | --- | --- | --- |
| task times 80% | fifo | 3965.3 ± 132.1 | 714.2 ± 33.2 | 59.3 ± 3.8 | 192.9 ± 19.6 |
| task times 80% | hungarian | 3353.9 ± 123.8 | 648.6 ± 33.3 | 75.2 ± 2.8 | 203.9 ± 23.1 |
| task times 80% | swarmshift | 3128.9 ± 177.0 | 463.6 ± 28.9 | 67.1 ± 3.0 | 84.1 ± 6.6 |
| task times 120% | fifo | 3461.7 ± 154.5 | 1058.1 ± 70.2 | 50.6 ± 4.5 | 173.7 ± 18.0 |
| task times 120% | hungarian | 3007.0 ± 156.1 | 1071.8 ± 120.3 | 70.8 ± 2.7 | 174.5 ± 19.9 |
| task times 120% | swarmshift | 2659.9 ± 151.3 | 666.1 ± 53.4 | 61.4 ± 3.7 | 80.9 ± 5.1 |
| staffing 80% | fifo | 3230.2 ± 92.6 | 638.1 ± 44.2 | 43.1 ± 5.0 | 157.0 ± 16.7 |
| staffing 80% | hungarian | 2820.9 ± 128.7 | 601.8 ± 52.1 | 67.3 ± 2.7 | 157.5 ± 17.7 |
| staffing 80% | swarmshift | 2584.6 ± 124.1 | 445.1 ± 29.2 | 52.9 ± 4.3 | 77.8 ± 4.8 |
| staffing 120% | fifo | 4519.2 ± 183.8 | 1098.3 ± 94.7 | 65.6 ± 3.5 | 210.3 ± 20.5 |
| staffing 120% | hungarian | 3511.2 ± 229.9 | 1233.2 ± 75.6 | 79.8 ± 3.0 | 228.6 ± 24.8 |
| staffing 120% | swarmshift | 3208.5 ± 289.9 | 754.0 ± 43.1 | 75.9 ± 3.0 | 89.4 ± 6.6 |

Reproduce: `swarmshift grid --suite sensitivity --seeds 0-9`

### What each model adds

Swarmshift with every model against Swarmshift with one switched off, each KPI pooled over the scenarios seed by seed (minutes and picks summed, on-time shares averaged). A model is kept when it passed its offline test and is better on at least 8 of 10 seeds on one KPI, and worse on 8 of 10 on none. In simulation, synthetic data.

| Model | Idle while work waits (KPI 1) | Blocked in aisles (KPI 2) | Orders on their truck (KPI 3) | Wrong-location picks (KPI 4) | Verdict |
| --- | --- | --- | --- | --- | --- |
| Task-arrival forecaster | +0.1% (5 of 10 seeds better, 5 worse) | -5.1% (10 of 10 seeds better, 0 worse) | +0.5 pts (10 of 10 seeds better, 0 worse) | +0.8% (5 of 10 seeds better, 5 worse) | kept: less blocked time on 10 of 10 seeds, more orders on time on 10 of 10 seeds |
| Task-time model | +0.2% (4 of 10 seeds better, 6 worse) | -0.3% (5 of 10 seeds better, 5 worse) | +0.0 pts (2 of 10 seeds better, 0 worse) | -0.2% (4 of 10 seeds better, 3 worse) | dropped: no headline KPI better on 8 of 10 seeds |
| Scan anomaly detector | -1.3% (7 of 10 seeds better, 3 worse) | -30.7% (10 of 10 seeds better, 0 worse) | +5.8 pts (10 of 10 seeds better, 0 worse) | -55.7% (10 of 10 seeds better, 0 worse) | kept: less blocked time on 10 of 10 seeds, more orders on time on 10 of 10 seeds, fewer wrong-location picks on 10 of 10 seeds |
| Tuned parameters | -2.9% (9 of 10 seeds better, 1 worse) | -15.3% (10 of 10 seeds better, 0 worse) | +5.2 pts (10 of 10 seeds better, 0 worse) | +3.4% (1 of 10 seeds better, 9 worse) | dropped: more wrong-location picks on 9 of 10 seeds |
| Every model, against rules only | -1.6% (7 of 10 seeds better, 3 worse) | -37.8% (10 of 10 seeds better, 0 worse) | +7.9 pts (10 of 10 seeds better, 0 worse) | -54.1% (10 of 10 seeds better, 0 worse) |  |

Reproduce: `swarmshift grid --suite ablation --seeds 0-9`
<!-- results:end -->

## Status

| Part | State |
| --- | --- |
| Floor geometry, single-file lanes, FIFO policy, event log (schema v1.7.0), KPI counters, CLI | Working, covered by tests and three golden logs |
| Replay viewer (React and PixiJS): floor with occupancy, tasks and trucks, playback, KPI tiles, dispatcher, reason card, override cards, KPI board, two runs on one clock, branching, director scenes, light and dark themes, phone layout | Working, with unit and end-to-end browser tests |
| Local API, `serve` and `demo` | Working |
| CI on Linux and Windows; the viewer deploys to Cloudflare Pages and the API to Render | Written; deploys switch on once the accounts are set up |
| Greedy and Hungarian baselines; Swarmshift's aisle cap with detours at a held gate, and its dispatcher, with due times | Working, covered by tests; the viewer shows each aisle's gate |
| Docks, bulk reserve, overflow slots and the vehicle pool; replenishment, inbound unloading and putaway, outbound loading with truck cut-offs, the cycle-count sweep | Working on the `tiny-full` and `peak` scenarios; the viewer draws vehicles and riders |
| Time separation, the driver's check and back-out (Swarmshift only) | Working; tests check that trucks and pickers never share an aisle under Swarmshift |
| Scans and what the system learns from them, wrong stock records and the counts that fix them, Swarmshift's pick lists following the latest records and hints, duplicate scans and count mismatches, breakdowns, absences, breaks, temporary staff and supervisor overrides | Working, with every fault at its bound tested under each policy; the viewer shows breaks, searches, down vehicles and absences |
| Orders shaped by UCI Online Retail II, volume calibration, all eight scenarios and the CSV order import; Swarmshift's reserve pool, fairness limits and overflow placer | Working, covered by tests |
| The grid runner, `summary.json`, the report and the sensitivity check | Working, covered by tests; the deploy runs the grid for the hosted viewer |
| Running a new scenario from the viewer (`POST /api/runs`, a run form, order volume) | Working locally, with API and browser tests; hosted once the deploys are on |
| Forecaster, task-time model, scan anomaly detector, Optuna tuning; each kept only if a test shows a gain | Working, committed in `models/`. All three trained models pass their offline tests (forecaster error 2.2 against 9.1 for the moving average; task times 73 s against 92 s for standard times; rule plus detector find 97% of injected scan errors, the rule alone 76%). Tuning passes its own: its best trial beats the defaults on unseen seeds. The ablation keeps the anomaly detector (less blocked time, more orders on time and fewer wrong-location picks on 10 of 10 test seeds) and the forecaster (less blocked time and more orders on time on 10 of 10). The tuned parameters cut idle and blocked time and add on-time orders, but add wrong-location picks on 9 of 10 seeds, and the task-time model shows no gain on 8 of 10. Runs leave those two off |
| Test results for a normal and a stress scenario against FIFO, the full grid, the sensitivity check and the ablation; the step-by-step notebook | Working: see [Results](#results), from the summaries in `results/`, and `notebooks/rules_step_by_step.ipynb` |

The full design is in [`docs/superpowers/specs`](docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md).

## Repository layout

```
src/swarmshift/   Python package: floor, sim, observe, policies, kpi, log, cli
data/             layouts, scenarios and labelled assumptions (assumptions.yaml)
models/           the trained models and models.json (their tests, tuning and verdicts)
web/              replay viewer (bun, Vite, React, TypeScript, PixiJS)
tests/            pytest suite, including golden logs in tests/golden/
results/          the grid summaries the Results tables come from (summary, sensitivity, ablation)
notebooks/        rules_step_by_step.ipynb, built and run by scripts/make_notebook.py
docs/             design spec, implementation plans, the figures in this README, and the logo in docs/brand/
```

## Development

```sh
uv run pytest                                   # Python tests
uv run pytest -m slow                           # a full peak shift under each policy, and the notebook
uv run python scripts/make_notebook.py          # rebuild the notebook with its outputs (about 30 s)
uv run ruff check && uv run ruff format --check
cd web && bun install && bun test tests && bun run typecheck
bunx playwright install chromium-headless-shell && bun run build && bun run e2e   # browser test
```

If you change the simulation on purpose, regenerate the golden logs with `UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py` and say why in the commit. Commits follow `type(scope): description`.

Then refresh the results with one command (about 30 minutes on 4 cores; add `--tune` to retune first, about 8.5 hours more):

```sh
uv run swarmshift refresh
```

It runs the ablation first, because `keep` picks the models the other two suites run with, then the main and sensitivity grids. It copies the three summaries into `results/`, replaces the Results section between this README's markers, rebuilds the notebook, and ends with the check the tests make. On a second machine, copy back `models/models.json`, `results/`, this README and the notebook, then run `uv run swarmshift refresh --check` here.

Commit those four together. A test fails while `results/` is stale against the data, parameters or models, and another while the README's Results section differs from what `report --readme` prints.

The figures are built with one script each in `docs/figures/`: `node docs/figures/aisle.mjs`, then `dispatcher.mjs`, `aisle-cap.mjs`, `reported.mjs` and `driver-check.mjs`. Each writes a dark and a light SVG with the rounded corners built in. Figs 3–5 also take `--audit`, which checks the paint order from the geometry and that every part rests on another, and `--check <dir>`, which writes pages for anatomy's line check (`scripts/lines.mjs`).

The logo files in `docs/brand/` come from the team's Figma file. The viewer uses copies in `web/public/` (`logo.svg` and `favicon.svg`), so update both when the logo changes.

## Data

Every person, SKU and layout in the simulation is synthetic, and the assumptions are labelled in `data/assumptions.yaml` and the scenario files. No real worker data is used. Two public sources shape the work.

**Orders** follow [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) (Chen, 2012, CC BY 4.0), two years of invoices from a UK online retailer. The simulation reads one file derived from it, `data/demand/uci-online-retail-ii.json`: the 4,000 most-ordered products, how many products each invoice has, and the share of invoices in each half hour of the trading day. The fastest movers sit nearest the front of the floor. To rebuild the file from the source:

```sh
uv run swarmshift data fetch   # download the zip to data/raw/uci/ and check its SHA-256
uv run swarmshift data build   # write data/demand/uci-online-retail-ii.json
```

`build` drops cancellations, returns and codes that aren't products, such as postage. A trolley holds 20 lines and 37.4% of invoices have more, so orders follow the other invoices and average 9 lines.

**Volumes** come from the simulation itself. `scripts/calibrate.py` searches for each day's order volume on training seeds 100 to 109, which no reported result uses, and writes `data/demand/calibration.json`:

| Scenario | Lines an hour | FIFO pickers busy |
| --- | --- | --- |
| `normal` | 334 | 75.7% (target 75%) |
| `peak` | 912 | 89.9% (target 90%) |

Peak's order volume is a stress setting, not a measured season. The seasonality we can measure is at the Port of Colombo: in 2025 its busiest month handled 1.09 times the containers of the mean month ([CBSL Monthly Economic Indicators, September 2026](https://www.cbsl.gov.lk/sites/default/files/cbslweb_documents/statistics/mei/MEI_202609_e.pdf), table 13, data from the Sri Lanka Ports Authority). That factor raises peak's inbound pallets from 18 to 20 a truck. Normal volume times 1.09 left FIFO pickers only 62% busy, because peak has 22 people picking to normal's 16, so the team set peak's orders by the design's 90% floor instead. CBSL's table prints only September and the year to date, so the 12 months in `data/demand/cbsl-port.yaml` are read from the chart beside it. They match both printed totals within 0.02%.

**Scenarios** live in `data/scenarios/`, and each one after `normal` and `peak` extends `peak` in a few lines:

| Scenario | What it is |
| --- | --- |
| `normal` | 16 pickers and 2 counters at normal volume, with peak's drivers |
| `peak` | 22 pickers (6 of them temporary), 2 counters, 6 reach-truck and 4 forklift drivers, peak volume |
| `absent15` | peak with 15% of people absent, drawn per seed |
| `scans20` | peak with 20% of scans missing |
| `spike` | peak with orders at +60% for an hour from 10:30 |
| `breakdown` | peak with reach truck RT3 down from 09:30 to 11:30 |
| `faults` | the breakdown and the missing scans together, for the demo only |
| `large` | peak on a 40-aisle floor, to show the simulation scales; no results rest on it |

**Your own orders.** `swarmshift run` takes a WMS export in place of generated orders:

```sh
uv run swarmshift run --scenario peak --policy swarmshift --seed 0 \
  --orders data/samples/orders.csv --locations data/samples/locations.csv -o sample.json.gz
```

`orders.csv` has one row per order line: `order_id, sku, qty, created_at`, where `created_at` is `HH:MM`, `HH:MM:SS` or an ISO date-time. The optional location master gives the face of each of the export's codes: `sku, aisle, bay, side, level`, with bays and levels counted from 1. Without it, `sku` must be one of the layout's own SKUs (`S0001`…). Orders from before the shift wait at 06:00 as the overnight backlog. Orders after it ends are left out, and the command says how many. A file that doesn't fit exits with code 2 and names the row and column. The samples in `data/samples/` are 300 orders drawn from the UCI profile by `scripts/make_sample_orders.py`.

## Third-party material

- **Libraries:** SimPy, NumPy, SciPy, pydantic, FastAPI, React, PixiJS, Vite, and json-schema-to-typescript; openpyxl reads the UCI workbook in `data build` only.
- **Figures:** drawn with the isometric kit from [anatomy](https://github.com/wheresryan22/anatomy) (MIT), vendored in `docs/figures/kit/` with its licence.
- **Badges:** [m3 Markdown Badges](https://github.com/ziadOUA/m3-Markdown-Badges).
- **AI tools:** we used Claude (Anthropic) to help design and write the code and documents. We review and test everything it produces.

## License

[Apache-2.0](LICENSE). The names "Swarmshift" and "Hotfixers" and the Swarmshift logo are not licensed; see [NOTICE](NOTICE).
