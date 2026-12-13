# Swarmshift Round 2 prototype: design

**Date:** 29 Nov 2026, updated 2 Dec 2026 for the Round 2 brief · **Status:** draft for approval · **Owner:** Ravindu (AI & tech lead)

**Inputs:**
- **The organisers' Round 2 brief** ("NEXUS 2026 Ideathon, Round 2 Brief: DEVELOP: Build & Validate Your Solution", received 2 Dec). It is binding for what we submit and how it is marked. Where this doc and the brief disagree, the brief wins.
- The 2 Dec team decisions on the brief: the box at the top of 03 Build and the 2 Dec row of the 00 Start Here decision log (§6).
- The Round 1 proposal as submitted on 24 Nov. It is binding for what the prototype promises.
- The architecture doc ([Swarmshift prototype: architecture, stack and demo plan](https://claude.ai/artifact/TLsEfLzr1oBfZjumNYcsCm)).
- 03 Build. Parts of it are out of date: it says "no trained model" and lists Streamlit.
- 01 Scenario, and the design conversation of 29 Nov.

Where this doc says **(my call)**, the design conversation did not settle it. The author chose it and the team can change it. Everything else was decided in the conversation, or on 2 Dec.

---

## 1. Intent

Round 2 of the NEXUS '26 Ideathon runs **1 to 14 Dec 2026**. Submissions close **Mon 14 Dec at 11:59 PM**, and late submissions are not accepted. The team's internal deadline is Sat 12 Dec. Scores reset, and the top 6 teams go to the 20 Dec Grand Finale.

The brief asks us to "take your Round 1 proposal and turn its core mechanism into something reviewers can run, test and inspect". A full product is not required, "but the core idea must genuinely work". It also says: "A clickable interface alone (for example Figma) is not enough if your idea depends on AI, optimization or simulation. That mechanism must be shown working."

**What we submit.** One Google Drive folder, shared as "Anyone with the link can view", with its link submitted through the official portal:

1. **Technical report.** One PDF, up to 5 pages excluding references, with six required sections:
   1. Problem and validation
   2. Solution and architecture: one diagram, the core mechanism and why this technology fits. "Say where a simpler method would do."
   3. Nature lens: the organism or system, the principle, the mapping to a concrete part of the design, and where the analogy breaks down
   4. Prototype and testing: what we built, how to run it, test results against a baseline, and honest limitations
   5. Feasibility and impact: 2 to 4 KPIs (baseline, target, assumption) and a short five-model snapshot table
   6. Disclosures and references: all datasets, libraries, APIs and AI tools used, each member's role, and a privacy note

   The working draft is the Drive doc "10 Round 2 Technical Report".
2. **Working prototype.** One prototype link, plus a short README with that link and any login details. The brief rates a hosted demo that opens in a browser as best.
3. **Demo video.** Up to 5 minutes: a screen recording with voice, uploaded to the folder as a video file. It covers the problem, the solution, the prototype running ("a real demonstration of the core mechanism, not slides or screenshots"), test results against the baseline in normal and stress or exception cases, and limitations and deployment. Production quality and editing are not scored. "The prototype demonstration carries the most weight."

"Evaluators start with the report and the video." The prototype link is there to confirm the prototype works, and no evaluator is expected to install software or set anything up.

**Testing (brief section 06).** Test the core mechanism in two scenarios: normal conditions, and a stress or exception case such as "30% more orders, a missing stock record, a blocked aisle or bad sensor data". For each, record the **input**, the **baseline** (a manual method or simple heuristic on the same data), the **result** and the **metric** (how it was measured, with limits). "A performance claim without a reproducible test loses marks." Simulated data and assumptions must be labelled, and simulated results must not be presented as real-world savings.

**Rubric (out of 100)**

| Criterion | Marks | Where this design answers it |
| --- | --- | --- |
| Working prototype (core mechanism) | 30 | The hosted link runs the real simulation on a reviewer's input (§5.9), and the video shows it |
| Testing and results vs baseline | 20 | Two scenarios against FIFO on the same seeds, reproducible by one command (§5.3, §5.6) |
| Technical approach and justification | 15 | Greedy and Hungarian baselines, and a rules-only ablation that shows what each model adds (§5.6, §5.7) |
| Problem understanding and validation | 10 | Report section 1; interview I-01 (§8) |
| Nature-inspired design | 10 | Report section 3: the dispatcher, aisle cap and overflow placer each map to one colony rule |
| Feasibility, KPIs and impact | 10 | The four KPIs (§5.6), the CSV import (§5.3) and the five-model snapshot |
| Integrity, disclosure and clarity | 5 | `assumptions.yaml` labels, the declared libraries (§3) and the README |

The brief also lists what is **not rewarded**: "expensive tools, AI components added for their own sake, polished editing, team size or unsupported percentage claims. A simpler method is fine when justified."

The prototype is a **warehouse simulation with an animated floor view**. The Python core does all the deciding and writes event logs, and the browser viewer plays them back. From the hosted link, a reviewer can also change an input, have the hosted API run the real simulation, and watch the new run. The saved runs are the fallback.

**Success looks like:**
- a hosted link that judges open with no install and no login, where they can run a changed scenario, not only replay saved runs;
- a test table for two scenarios (normal, and one stress or exception case) against FIFO, where every number is reproduced by one command;
- a video of 5 minutes or less that covers the brief's five items, recorded from fixed links;
- a report of 5 pages or less with the six sections;
- an honest KPI table across 240 seeded runs, including the places where Hungarian assignment wins;
- a one-command local run.

## 2. Goals, non-goals, anti-goals

**Goals**
- Simulate the scenario warehouse so that aisle blocking *emerges* from the model. It must not come from a formula we wrote.
- Run four policies (FIFO, greedy, Hungarian, Swarmshift) on identical seeds and identical floor physics. The one deliberate difference is Swarmshift's time separation (§5.5).
- Measure the four proposal KPIs and report the mean and spread over 10 test seeds for each of the 6 scenarios.
- Build the four ML models and the Optuna tuning promised in proposal §5.2, and **keep each one only where a test shows what it adds** over the rules alone (decided 2 Dec; the brief does not reward "AI components added for their own sake"). The rules must still work when every model is switched off.
- Build a viewer with replay, a run form, split screen, reason cards, director mode and a KPI board. It runs in three modes (§5.9).
- Give reviewers several ways in. The first is the hosted link, where they replay saved runs and **run a changed scenario on the hosted API**: the brief's evaluators install nothing. The others are `uv run swarmshift demo`, a CLI run of their own scenario, opening a log file, and branching a run with an override.
- Provide a notebook that walks through the rules step by step (promised in proposal §6).
- Cover the brief's five video items with the architecture doc's scenes (§5.14), and every row of its rubric table. Where this doc says nothing, the brief, the architecture doc and the submitted proposal still bind, in that order.

**Non-goals**
- A real WMS connector, a handheld app, real warehouse or worker data.
- Learning thresholds from real shifts.
- Multiple shifts and handover. Each run is one 8-hour shift.
- Layout planning or routing optimisation. All policies route S-shape.
- An isometric view. It is a stretch goal, only if we are on track at the Fri 4 Dec check.
- Streamlit and Plotly. They are replaced, and the change is declared in the README.

**Anti-goals: these count as failure even if the prototype works**
- **Rigged baselines.** Examples: FIFO with an invented radio delay; baselines seeing worse data than Swarmshift; tuning on test seeds.
- **Circular results.** The best cap k\* or the flow-density curve is written in rather than measured from the simulation.
- **Claims beyond the simulation.** Every number is labelled "in simulation, synthetic data". A simulated result is never presented as a real-world saving, including the overtime figure (§5.6).
- **A performance claim with no reproducible test.** Every number in the report and the video comes from a seeded run that one command repeats.
- **AI added for its own sake.** A model that shows no gain over the rules alone is not claimed as a benefit.
- **Ranking or scoring individual workers,** or storing any personal data.
- **Decisions computed in the viewer.** The viewer only replays and requests runs.
- **A language model in the decision loop.**
- **Hiding where Hungarian wins.**
- **Moving blocking somewhere else and calling it a reduction.** Gate holds count as blocked time (§5.6).

## 3. Constraints

- **Time.** Build from 30 Nov to 12 Dec, and submit by Mon 14 Dec, 11:59 PM. **No cuts (5 Dec).** The team builds the whole design: the overflow placer, cycle counts and loading all ship. The earlier cut order (overflow placer first, then cycle counts and loading) no longer applies.
- **Team.** Four people working fluidly across folders. The 21 Nov split is the default: Ravindu on simulation, rules and ML; Gihan on the viewer and director mode; Malindu on baselines, the run grid and the KPI board (with Gihan); Lahiru on the README, run instructions and the outside-reviewer test on Thu 10 Dec. Report sections have their own owners (§5.13).
- **Evaluators install nothing.** The brief's evaluators use the hosted link and the video. A reviewer who runs it locally needs only uv: no make, no bun, and it must work on Windows.
- **Determinism.** The same scenario, policy, seed, parameters and overrides must give a byte-identical log.
- **Privacy.** Synthetic worker IDs only. Task and scan events only.
- **Declared third-party material.**
  - Libraries: SimPy, NumPy, SciPy, LightGBM, scikit-learn, Optuna, FastAPI, pydantic, React, PixiJS, Tailwind, shadcn/ui, visx, Framer Motion.
  - Datasets: UCI Online Retail II (CC BY 4.0) and the CBSL Monthly Economic Indicators.
  - The README declares whatever is actually used. OR-Tools probably isn't needed (SciPy covers the assignment), and Streamlit and Plotly are gone.
- **Tooling.** Python 3.12, uv, ruff, pytest. TypeScript with bun and Vite.
- **Commits.** Small and incremental, written as `type(scope): description`, with no attribution trailers.
- **Licence.** Apache-2.0. The team keeps the copyright, and the NEXUS handbook confirms that teams keep full ownership of their IP.

## 4. Approaches considered

| Approach | What it means | Trade-off |
| --- | --- | --- |
| A. Log format first, then in parallel | Hand-write the event-log schema and layout on Mon 30 Nov. The simulation and the viewer then grow side by side; the viewer starts on a hand-made log. | Most parallel work. But the format gets designed before any simulation exists, and the decisions below (lanes, shared aisles, true vs observed state, branching) make it harder than it looks. Gaps found later break both sides. |
| **B. One thin working path first, then in parallel (chosen)** | On Mon and Tue, build the thinnest real path: 2 aisles, 3 pickers, FIFO, a real SimPy run writing a real log, the viewer playing it, and `swarmshift demo` serving it. Freeze the log at v1 on Tue 1 Dec evening, then split the work. | The format comes out of working code. Integration risk goes on day 2 instead of 4 Dec. The viewer work by teammates waits about a day and a half. |
| C. Simulation first, viewer last | Finish the simulation and all 240 runs by 4 Dec, then build the viewer. | The numbers are solid earliest. But 03 Build already warned that animation is slow, and this pushes it into the last week. |

**Chosen: B.** Every decision in the conversation shows up in the log format. It is safer to let the format come out of running code than to guess it.

## 5. Design

### 5.1 Repository layout (my call)

```
swarmshift/
  pyproject.toml            one uv project, Python package "swarmshift", CLI entry point "swarmshift"
  src/swarmshift/
    floor/                  layout loading, the movement graph, aisle lanes
    sim/                    SimPy processes: people, vehicles, tasks, orders, scenarios, overrides
    observe/                the observed state: export ticks, scans, missing-scan injection
    policies/               fifo, greedy, hungarian, swarmshift (dispatcher, aisle controller, overflow placer)
    kpi/                    KPI counters and run summaries
    log/                    event-log models (pydantic), writer, JSON Schema export
    ml/                     forecaster, task-time model, anomaly detector, Optuna tuning
    api/                    FastAPI app: run jobs, cache, serves the built viewer
    cli.py
  data/
    layouts/                scenario-warehouse.yaml, tiny-2-aisle.yaml, ...
    scenarios/              normal.yaml, peak.yaml, absent15.yaml, scans20.yaml, spike.yaml, breakdown.yaml
    assumptions.yaml        every speed, time, rate and count, each labelled with its source or as an assumption
    raw/                    downloaded datasets (gitignored; fetched by `swarmshift data fetch`)
  models/                   trained model files (small, committed so reviewers need not train)
  runs/                     generated output (gitignored); the published set is built by `swarmshift grid`
  web/                      viewer (bun, Vite, React, TypeScript, PixiJS)
  notebooks/rules_step_by_step.ipynb
  tests/                    pytest; tests/golden/ holds the reference logs for the tiny scenarios
  docs/superpowers/specs/
  Makefile                  shortcuts for the team only
```

The architecture doc sketched top-level `sim/`, `ml/` and `api/` folders. They become subpackages of one Python package instead. That gives one install, one lockfile and one test command, and it lets the reviewer command be just `uv run swarmshift demo`.

### 5.2 Floor model

The floor is the representative warehouse: about 8,000 m², 4,000 SKUs. All dimensions are labelled assumptions in `assumptions.yaml`.

- **Storage**
  - 20 aisles, A01 to A20, with 25 bays on each side.
  - Each bay position has pick faces on both sides and 4 levels. That gives one forward pick face for each of the 4,000 SKUs.
  - SKU-to-face slotting is fixed for the run and class-based: fast movers sit nearest the front cross-aisle **(my call)**.
  - **How (my call, 5 Dec).** Faces are ordered by slot position from the front, then aisle, side and level. With a demand profile (§5.3), the k-th face's SKU takes the k-th most frequent UCI code's weight. With more SKUs than codes, as on the 40-aisle floor, the face at position p of N takes the weight of rank floor(p·M/N), where M is the number of codes.
- **Other areas**
  - A bulk reserve zone of pallet racking sits near the docks. Only reach trucks work there.
  - 6 dock doors, with staging lanes next to them.
  - A depot where pick lists start and finished picks are dropped at staging.
  - **Where they sit (my call, 5 Dec).** The docks D1 to D6 are on the front wall, 8 m in front of the front cross-aisle, spread evenly across the aisles. Each has one staging lane 4 m in front of the cross-aisle. Vehicle parking (PK) is at the end of the staging row. Bulk reserve is a column of 40 locations with 4 pallet positions each, beside the last aisle between the two cross-aisles. Each aisle has 4 overflow slots, spare top-level positions at evenly spaced bays.
- **Movement graph**
  - Nodes: aisle ends, lane slots, docks, staging, reserve locations, the depot and vehicle parking.
  - Cross-aisles at the front and back, and the open areas, flow freely with no blocking. Travel time there is distance divided by speed.
- **Aisle lanes: the core mechanism**
  - Each aisle is a single-file lane of 25 slots, one per bay position.
  - Aisles are one-way, alternating in direction: odd aisles are entered from the front, even aisles from the back. This is S-shape routing.
  - A slot holds at most one occupant. A mover advances to the next slot only if it is free.
  - A picker stopped at a face holds its slot for the whole pick time. Anyone behind it waits, and that waiting is blocked time.
  - A reach truck in an aisle holds two adjacent slots **(my call)** and blocks the lane the same way.
- **Entry**
  - Each aisle has an entry point. A mover waits there while the first slot is taken. That wait counts as blocked.
- **Back-out (the stuck-picker timeout from 01 Scenario)**
  - A picker blocked inside an aisle for longer than T backs out to the entry, once every slot behind it is empty.
  - While it backs out, entry to the aisle is held.
  - The picks it still owes in that aisle move to the end of its list.
  - T is tuned by Optuna, from a default of 90 s. A picker blocked that long re-checks the slots behind every 5 s. Back-out is part of the aisle controller, so only Swarmshift uses it (§5.5).
  - Only pick lists back out. A count task is one location in one aisle, so backing out would only send the counter back in. A picker whose only owed aisle is the one it backed out of goes straight back in **(my call, 5 Dec)**.
- **Mixed traffic.** Pickers and trucks share aisles, which is current practice at many sites. Only Swarmshift adds time separation.
- **Speeds and times.** Every value is an assumption in `assumptions.yaml`. Task times and staffing are also varied by ±20% in a published sensitivity check (§5.12). Starting values **(my call)**:
  - picker walking with a trolley: 1.0 m/s
  - pick time per line: lognormal, mean 12 s
  - reach truck: 2.0 m/s in the open, 1.0 m/s inside an aisle; 40 s to lift or lower a pallet
  - forklift: 2.5 m/s; 60 s to load or unload each pallet
  - cycle count: 90 s per location
  - wrong-location search penalty: 180 s, times 1.5 for temporary staff
  - radio-in after a lost `done` scan: 180 s **(my call, 5 Dec)**
  - a breakdown reaches the system 120 s after it happens **(my call, 5 Dec)**
  - bay width: 2.7 m
- **A second, larger layout,** `data/layouts/large-40-aisle.yaml` (40 aisles, 8,000 SKUs), must load, run and render. It appears in scene 8 to show scalability, and no KPI claims rest on it **(my call)**. **(5 Dec)** It has 25 bays a side and 4 levels, 6 docks, 80 reserve locations of 4 positions, and 4 overflow slots an aisle. The `large` scenario runs the peak day on it. At seed 0 a shift runs in 2.2 s (FIFO) to 4.5 s (Hungarian), its log is 614 to 718 KB gzipped, and the viewer draws all 40 aisles.

### 5.3 People, vehicles, work and scenarios

**People**
- Each person is an agent with a synthetic ID (W01 and up), a set of licences (pick, count, reach, forklift), a role for the FIFO baseline, and a group (permanent or temporary).
- Temporary staff hold only the pick licence. They pick 15% slower and pay the larger search penalty. The scenario check refuses a temporary person with any other licence **(5 Dec)**.
- **Absences (my call, 5 Dec).** A scenario's `absent` share (at most 0.5) picks `floor(share × n)` people at shift start, from the `absences` stream, so each seed draws its own. They have no worker, are never free or idle, and carry `absent: true` in the log header.

**Peak staffing (assumption)**
- 24 pickers, 6 of them temporary.
- 6 reach-truck drivers, 2 of whom also hold a pick licence.
- 4 forklift drivers, 1 of whom also holds a reach licence.
- 2 permanent pickers also hold the count licence.

A normal day has 18 pickers and the same drivers. In `data/scenarios/normal.yaml` **(5 Dec)** they are W01 to W18, with W17 and W18 counting, and peak's drivers W25 to W34.

In `data/scenarios/peak.yaml` **(my call, 5 Dec)**, W17 and W18 are the two counters, W19 to W24 are temporary, W25 to W30 drive reach trucks (W25 and W26 also pick), and W31 to W34 drive forklifts (W31 also holds a reach licence). Its volume comes from calibration (Orders, below).

**Vehicles**
- A pool of 6 reach trucks and 4 forklifts, parked near the docks.
- A licensed person collects a free vehicle when a task needs one.
- **How (my call, 5 Dec).** Vehicles are agents of their own. A task that needs a vehicle reserves the lowest-id free one of its kind when it is assigned. The person walks to parking, waits there if none is free after all, and rides it. They keep it while their next task needs the same kind, and park it otherwise. Waiting for a vehicle is not blocked time. KPI 1 counts people and vehicles apart: a parked, free vehicle is idle while a task that needs its kind waits.

- **Breakdowns (my call, 5 Dec).** A scenario lists `breakdowns: [{vehicle: RT3, from: "09:30", until: "11:30"}]`. A parked vehicle goes down at `from`. A vehicle in use goes down when its driver parks it, and its driver parks it after the current task. The system hears 2 minutes later (`reported_down`), so until then the observed state still counts the vehicle free and a policy can assign work for it. The pool never hands out a down vehicle, so that driver waits at parking for another or for the repair. A repair at `until` is seen at once. A down vehicle is never idle in KPI 1.

**Breaks**
- One 30-minute break per person, staggered in three groups starting at 10:15, 10:45 and 11:15 **(my call)**.
- **How (my call, 5 Dec).** A scenario's `breaks` section sets the start times and the length. Person k in id order, absent or not, is in group k mod 3, so absences don't move anyone's break. At their time, or after their current task, a person parks any vehicle, walks to the depot and rests until the break's length has passed since it began. The system knows the schedule, so a person on break is not free, and KPI 1 skips them. `peak` has breaks; the 1-hour test scenarios don't.

**Task classes**

| Class | Who | What |
| --- | --- | --- |
| Pick | pick licence, on foot | A pick list of up to 20 lines (trolley capacity), visited in S-shape order, then dropped at staging |
| Replenish | reach licence and a reach truck | Move a pallet from bulk reserve to a pick face when its stock falls below its minimum |
| Putaway | reach licence and a reach truck | Move an inbound pallet from staging to bulk reserve (or overflow) |
| Unload | forklift licence and a forklift | Move inbound pallets from a truck to staging |
| Load | forklift licence and a forklift | Move staged orders onto their outbound truck before it departs |
| Cycle count | count licence, on foot | Count one location. Also triggered by anomaly flags |

**Orders**
- Built from UCI Online Retail II: invoices become orders.
- The 4,000 most frequent StockCodes are mapped to the 4,000 SKUs by popularity rank.
- Order arrivals follow the intraday profile of invoice timestamps.
- **How (my call, 5 Dec).**
  - `swarmshift data fetch` downloads the UCI zip to `data/raw/uci/` and checks its pinned SHA-256. `swarmshift data build` turns it into one committed demand profile, `data/demand/uci-online-retail-ii.json`, which names its source, licence (CC BY 4.0) and row counts.
  - Rows kept: invoices that are not cancellations (no `C` prefix), with quantity and price above 0, and stock codes that start with five digits, which leaves out postage, bank charges and manual entries. That keeps 1,036,877 of 1,067,371 rows, in 39,516 invoices.
  - The profile holds the 4,000 most frequent codes by invoice lines, how many invoices have each count of distinct products, and the share of invoices in each 30-minute bin of the trading day. The day runs from the first to the last bin holding at least 0.5% of invoices: 08:00 to 19:00.
  - A scenario opts in with `orders: {lines_per_hour: …, demand: <profile>}`. Without `demand` the old generator runs, so the tiny test floors keep their golden logs.
  - **Lines per order** follow the invoice histogram, limited to invoices of at most 20 lines, the trolley's capacity. 37.4% of invoices have more, so orders average 9 lines where invoices average 25. Volume is calibrated in lines, so this changes how work is grouped into lists, not how much there is. Splitting long invoices across several lists is the alternative (§8).
  - **Arrival times** follow a Poisson process whose rate follows the intraday shape, stretched so the trading day's 11 hours cover the 8-hour shift. Expected lines over the shift equal `lines_per_hour` × shift hours. A scenario's `surges: [{from: "10:30", minutes: 60, factor: 1.6}]` multiply the rate inside their window, and the order-volume parameter scales all of it. Times come from inverting the cumulative rate at sums of Exp(1) draws on the `arrivals` stream, rounded to whole milliseconds, so no stream is added.
  - **An order's lines** are distinct SKUs drawn by weight, without replacement, on the same stream.
- **Volume calibration (my call):** set normal-day volume so that FIFO pickers are about 75% busy. Peak volume is normal volume times the ratio of the peak month to the mean month in CBSL port volumes. If that leaves FIFO pickers less than 90% busy on the peak day, tell the team instead of quietly raising the volume.
- **Calibration result (5 Dec).** `scripts/calibrate.py` bisects each day's lines an hour over training seeds 100 to 109, never the test seeds, and writes `data/demand/calibration.json`. A FIFO picker's busy share is the time from assignment to the task's end, over the time present less the break, for the people in the pick role.
  - `normal`: 334 lines an hour leaves FIFO pickers 75.7% busy.
  - The CBSL peak factor is 1.090: December 2025's 754,000 TEUs at the Port of Colombo over the mean month's 691,700. Normal × 1.090 is 364 lines an hour, which left FIFO pickers on `peak` 61.8% busy, because peak has 22 people in the pick role to normal's 16.
  - **The team decided on 5 Dec** to set peak's volume by the 90% floor instead: 912 lines an hour, 2.73 times normal, leaves FIFO pickers 89.9% busy. The CBSL factor still scales peak's inbound pallets, from 18 to 20 a truck, the part of the day the port's season reaches.
  - Peak's order volume is therefore a stress setting, not a measured seasonal ratio. The README and the report say so, and report the CBSL factor separately as the seasonality seen at the port.
  - **The CBSL figures.** Table 13 of the September 2026 Monthly Economic Indicators prints only September and January to September, so the 12 months of 2025 in `data/demand/cbsl-port.yaml` are read from the table's chart. Each month is the 2025 curve's anchor point in the PDF's vector paths, scaled by the 580 and 820 thousand TEU gridlines and rounded to 100 TEU. They match the table's September and January-to-September figures within 0.02%. CBSL's site refuses scripted downloads, so the PDF goes in `data/raw/cbsl/` by hand.
- **CSV import (scene 8).** `swarmshift run --orders export.csv` replaces the generated orders with a CSV of order lines (`order_id, sku, qty, created_at`). An optional `--locations` file supplies a location master (`sku, aisle, bay, side, level`). This is the shape of an adapter for a real WMS export, and a sample file ships with the repo **(my call)**.
- **How the import works (my call, 5 Dec).**
  - `created_at` is `HH:MM`, `HH:MM:SS` or an ISO date-time, read as a clock time on the shift's day. An order takes its first line's time. Orders from before the shift wait at its start, as the overnight backlog. Orders after it ends are left out, and the CLI says how many.
  - Without `--locations`, `sku` is one of the layout's SKUs (`S0001`…). With it, `sku` is the export's own code, and the location master says which face holds it. Bays and levels count from 1, and a bare aisle number such as `3` means A03. A SKU listed twice in one order becomes one line with the quantities added, and `qty` becomes the line's units.
  - A missing column, an empty file, an order over 20 lines, an unknown face, a code with no location, two codes on one face, or one code listed twice in the master exits 2 and names the file, row and column.
  - Imported orders get docks and due times as generated ones do. An import can't be scaled, so a run refuses one with an order volume other than 100%.
  - The params hash covers the files' bytes, and `header.params.orders_file` names the orders file with 8 hex digits of its SHA-256. The viewer's run label says where the orders came from.
  - The samples in `data/samples/` are 300 orders (2,763 lines) drawn from the UCI profile and written with the real stock codes, plus a location master for the 1,490 codes they use (`scripts/make_sample_orders.py`, seed 500). On `peak` every policy finishes 299 of the 300.

**Cut-offs (assumption)**
- Trucks depart at 10:00 and 13:30.
- Orders received before 08:30 go on the 10:00 truck. Orders received before 12:00 go on the 13:30 truck. Later orders are not counted.
- An order meets its cut-off when every line is picked, staged and loaded before its truck departs.

**Inbound**
- Inbound trucks arrive on a fixed schedule (assumption).
- Their pallets are unloaded, staged and then put away.
- **On `peak` (my call, 5 Dec).** A truck arrives every 60 minutes from 06:30 to 12:30, at D4, D5 and D6 in turn, with 20 pallets (18 on `normal`; peak's is normal's times the CBSL factor, see Orders). Each pallet is one unload task for a forklift (60 s at the dock), then a putaway task from its staging lane. Every policy fills bulk reserve first, with 60 free positions at shift start. When reserve is full the policy places the pallet in overflow. With no space left, the putaway is cancelled with its reason.

**Stock and replenishment (my call, 5 Dec)**
- Each forward face holds up to 40 units and starts with between 6 and 40. A pick line takes 1 to 3 units.
- A pick that leaves a face at 5 units or fewer raises one replenishment. The reach truck brings the nearest pallet of that SKU put away this shift, or else one from the SKU's home reserve location, and fills the face.
- Short picks are not modelled. A face stops at 0 and picking goes on.

**Outbound (my call, 5 Dec)**
- D1 to D3 are outbound docks. Each order's dock comes from its own random stream.
- A finished pick list is dropped in its dock's staging lane, not at the depot.
- Staged orders build one pallet per truck. A pallet closes at 8 orders, or 30 minutes before its truck leaves, and becomes one load task for a forklift. After that close, each order is a pallet of its own.
- A departing truck cancels the load tasks for it that nobody has started.

**Cycle counts (my call, 5 Dec)**
- A count task is one location, as the task table says, and takes 90 s.
- The sweep runs face by face, aisle by aisle, front to back, and starts again at the end. Two count tasks wait at any time, and a new one is released each time one is assigned.
- An earlier plan grouped 8 locations per task. On the 20-aisle floor that is one bay, a 12-minute stop that holds a single-file lane, and it drove FIFO's blocked time on `peak` from 1.6 h to 47 h. One location per task gives 5.3 h.

**Scan and location errors (my call)**
- At shift start, 5% of SKUs have a recorded face that differs from their true face.
- A picker sent to a recorded face where the SKU is missing pays the search penalty. They then find the SKU at its true face and scan it there. This happens under every policy, and every policy can see that scan.
- Two more error types are injected, so the anomaly detector has more than one kind to find:
  - duplicate scans, on 1% of scans
  - count mismatches, where a count scan disagrees with stock after recent picks, on 2% of count scans

  Every injected error is labelled in the log as ground truth.
- **How (my call, 5 Dec).**
  - **Scans.** Five kinds: `check_in` and `check_out` at an aisle, `pick` and `count` at a face (written `A03.s07.L2`: slot, side, level), and `done` where a task ends. Each is lost with the scenario's `scans_missing` share (default 0, at most 0.5), one draw per scan from the `scans` stream. A lost scan is still logged, with `missing: true`.
  - **Wrong records.** The 5% of SKUs, rounded down to an even number, are drawn from the `wrong_locations` stream and paired off across the whole floor. Each pair swaps true faces, so a face still holds exactly one SKU. A pick list is routed by the records in force when it becomes visible, which is what the WMS prints.
  - **The search.** At a face where the SKU isn't, the picker pays the search penalty, logged as a `pick` event with `wrong_location: true`. The line is then owed at the true face: that aisle joins the end of the list, or the line joins the aisle's owed lines if the aisle is still on it. The pick there is normal, and its scan carries the label `wrong_location`. A replenishment goes to the true face, because the driver reads the face label.
  - **Counts.** A count scans the SKU truly at the location. If the scan arrives and the location belongs to a swapped pair, both records are fixed. A lost count scan fixes nothing. On 2% of count scans the quantity is off by 1 to 3 units, labelled `mismatch`. Without face stock, a count carries no quantity and no mismatch.
  - **Duplicates.** 1% of the `pick` and `count` scans that arrive arrive again 1 s later, labelled `duplicate`, and change nothing the system sees. Only SKU scans are duplicated, because those are what the anomaly detector reads.
- A wrong record is corrected only by a cycle count of that location, under every policy. Who counts:
  - **FIFO:** the two people in the count role do blanket counts in a fixed sweep order. 01 Scenario describes this as today's practice.
  - **Greedy and Hungarian:** the same sweep, done by anyone with a count licence.
  - **Swarmshift:** the reserve pool counts flagged locations first, then follows the same sweep.
- So every policy can fix records. Swarmshift's advantage is targeted counts plus the last-scanned hint, not baselines that can never correct anything.

**Scenarios.** The four fault scenarios all start from the peak day **(my call)**, because the proposal's claims are about peak weeks.

| Scenario | Definition |
| --- | --- |
| normal | normal staffing and volume |
| peak | peak staffing and volume |
| absent15 | peak, with 15% of people absent, sampled per seed |
| scans20 | peak, with 20% of scans missing |
| spike | peak, plus order arrivals at +60% for 60 minutes from 10:30 (assumption) |
| breakdown | peak, with one reach truck out from 09:30 to 11:30, reported after a 2-minute delay |

A seventh scenario, `faults`, is for the demo only: the peak day with the breakdown and 20% missing scans together. It is used only for the scene 4 replay. It is not part of the 240-run grid, and no KPI claims rest on it **(my call)**.

**How scenarios are written (my call, 5 Dec).**
- A scenario may say `extends: peak.yaml`. Its mappings merge into the base's key by key, all the way down, and lists and plain values replace the base's. Every file names itself, and its paths resolve against its own folder. A cycle or a missing base fails at load with the file names.
- The params hash reads the scenario, layout and assumptions files, then every base and the demand profile. A scenario with neither keeps its old hash.
- `normal` extends `peak` with 18 pickers, 334 lines an hour and 18 inbound pallets a truck. `absent15`, `scans20`, `spike`, `breakdown` and `faults` each extend `peak` in a few lines; `spike` adds `surges: [{from: "10:30", minutes: 60, factor: 1.6}]`.
- `large` is demo only, like `faults`: the peak day on the 40-aisle layout (§5.2). No KPI claims rest on it.

**The brief's two test scenarios.** The report and the video lead with two scenarios against FIFO, and the full grid follows in a short extra table (decided 2 Dec):
- **Normal conditions:** `normal`.
- **Stress or exception:** one of `spike`, `scans20` or `breakdown`, chosen once the grid has run. The choice is made before anyone looks at which one flatters Swarmshift, and the other two stay in the extra table.
- **(6 Dec) The stress case is `spike`.** The brief's first example is "30% more orders", and the table below maps it to `spike`. The choice follows that mapping, not any scenario's results. The report heads it "an order surge", because +60% for an hour is about 7.5% more orders over the shift, and its input row gives the surge exactly. `scans20` and `breakdown` stay in the full table.

How the brief's stress examples map to what the simulation has:

| Brief's example | In the simulation |
| --- | --- |
| 30% more orders | `spike` (+60% for 60 minutes), or the order-volume parameter on a run (§5.9) |
| A missing stock record | The 5% of SKUs with a wrong recorded face, present in every scenario (KPI 4) |
| A blocked aisle | Nothing yet; see §8 |
| Bad sensor data | `scans20` (20% of scans missing), plus the injected duplicate scans and count mismatches |

**Overrides**
- A scenario file can list overrides, for example `{t: "10:42", type: reassign, task: <id>, worker: W07}` or `{t: ..., type: send_vehicle, vehicle: RT3, to: dock-2}`.
- The simulation applies them and logs them, and the policy carries on from the changed state.
- Task IDs are deterministic because each source of randomness has its own stream.
- An override that becomes invalid is logged as rejected. For example, the task may already be done.
- **How (my call, 5 Dec).**
  - A run applies the scenario's overrides plus its own (`--overrides`, or the API's `overrides`), sorted by time, at most 20. Each fires before anything else due at its moment, so it never depends on what else happens then. A task the WMS export shows at that same moment is not in the WMS yet.
  - `reassign` takes a waiting task off the queue and makes it the worker's next task, straight away if they are free. The assignment's policy is `override` and its reason "Supervisor override".
  - `send_vehicle` drives the vehicle's driver to an open-floor node after their current task, still riding. A node inside an aisle is refused when the scenario loads.
  - A rejection names why: no such task, not in the WMS yet, already done, already assigned to someone, cancelled, the worker is absent, the worker has no licence for it, the vehicle is parked or the vehicle is down.

### 5.4 True state and observed state

The simulation keeps two states:
- The **true state**: where everything really is.
- The **observed state**: what the system can know. It is built only from WMS exports and scan events.

Every policy decides from the observed state only. A test enforces this: policy modules cannot import the true state.

Observed-state rules (all rates and delays are assumptions):
- **New tasks.** They become visible only at the next WMS export tick, every 5 minutes.
- **A person becoming free.** Each finishing task sends a `done` scan. If that scan is missing (scans20), the person radios in 3 minutes later, and the system learns they are free then **(5 Dec: there is no other scan to learn it from, because a person waiting for work scans nothing)**. The radio wait is not blocked time, and KPI 1 counts it while work waits.
- **Positions.** The system knows the location of each person's last scan.
- **Aisle occupancy (5 Dec).** Each person is placed by their last scan that arrived: a `check_in`, `pick` or `count` scan puts them in that aisle, and a `check_out` or `done` scan takes them out. A lost check-out leaves a person seen inside until their next scan, or until a Swarmshift driver finds the aisle empty (§5.5), and a lost check-in hides them until a pick scan shows them.
- **Trucks at gates and back-outs stay exact (5 Dec).** Each is a request the handheld retries until the system answers, not a one-shot scan.
- **Task completion.** Taken from confirm scans. If the confirm scan is missing, the task looks in progress until the next export reconciles it. No policy reads tasks in progress, so this changes only the log **(5 Dec)**.
- **Breakdowns.** The system learns about them when the driver reports, 2 minutes later.
- **Records.** Pick lists are routed by the recorded faces, and a count that arrives fixes them (§5.3).

On the normal day the two states are almost identical.

### 5.5 Policies

**Shared interface**
- A policy decides one free person's next task from an `ObservedState` snapshot, or tells them to wait.
- Policies that have an aisle controller also decide admission at an aisle entry: admit, re-sequence the list, or hold.
- Every policy uses the same task-time estimator: the ML task-time model, or standard times when models are switched off.
- The engine asks every free person again whenever someone becomes free or takes a task, as well as at export ticks, longest idle first **(my call, 3 Dec)**. Without this, a Hungarian solve could save a task for someone who would not hear of it until the next export.
- Policy parameters have untuned defaults in code. A run can override them (`swarmshift run --param`, and `RunSpec.policy_params` for tuning), and the resolved values go into the log header and the params hash **(my call, 3 Dec)**.

**FIFO (today's manual practice)**
- Each person keeps one fixed role for the whole shift, as on the supervisor's static list.
- A free person takes the oldest observed task in their role's classes.
- Pick lists follow S-shape order. Aisles are shared, there is no cap, and there are no location hints.

**Greedy**
- A free person takes the nearest observed task (by travel time from their last observed position) in any class they're licensed for.
- Otherwise the same as FIFO.

**Hungarian**
- On every decision (someone becomes free or takes a task, or an export tick), it re-solves `scipy.optimize.linear_sum_assignment`. The matrix is every free person against every observed waiting task, and a pair the person isn't licensed for is never assigned.
- Cost = estimated travel time + estimated task time + w_late × estimated minutes late.
- Minutes late are counted for the tasks a solve leaves unassigned too. A task left now is assumed to start `postpone_s` (300 s, untuned) later, and each pair's cost is offset by w_late times the minutes that leaving the task would cost. Without the offset, a solve with more tasks than free people steers away from exactly the tasks about to miss their truck **(my call, 5 Dec)**.
- Otherwise the same as FIFO.
- It re-solves on every decision, not on a fixed timer, which gives it its best showing **(my call)**. There is no debounce: a solve takes milliseconds, and a debounce would only delay its assignments **(my call, 3 Dec)**.

**Swarmshift**
- **Dispatcher**
  - Stimulus for task class j: s_j = a·(queue length) + b·(oldest age) + c·(deadline urgency) + d·(forecast arrivals in the next 30 minutes). The forecast term is 0 when the forecaster is off. d starts at 0.2 **(my call, 6 Dec)**.
  - Deadline urgency sums max(0, 1 − slack / 30 min) over the class's waiting tasks with a due time. Slack is the time to the due time less the task's standard time, so a task adds 0 with half an hour to spare and 1 with none. c starts at 1 **(my call, 5 Dec)**.
  - Threshold θ_ij for person i and class j:
    - It starts from licences and primary skill.
    - It falls by ξ after person i does a task of class j, rises by φ when they don't, and stays within bounds.
    - It resets each run.
  - P_ij = s_j² / (s_j² + θ_ij²). The dispatcher offers the licensed class with the highest P that has observed waiting work. The seeded random stream breaks ties.
  - Within that class it picks the oldest task. A travel weight λ is available, defaulting to 0 and tuned by Optuna.
  - For pick work, it skips pick lists whose first aisle is at its cap. A free picker then takes another list instead of joining the queue, which is what scene 3 shows **(my call)**. If every waiting list starts at a capped aisle, it offers the oldest anyway, and the gate re-sequences or holds the picker; idling while work waits would raise KPI 1 **(my call, 3 Dec)**.
  - **Reserve pool:** R multi-licensed people do cycle counts while total stimulus is below a peak level Ŝ. They are released to urgent work above Ŝ and go back below 0.8·Ŝ.
    - **How (my call, 5 Dec).** The pool is the first R present people (`reserve_size`, default 2) who hold the count licence and at least one other, by most licences, then id. Total stimulus is the sum of every class's stimulus over the observed waiting work. The pool starts out counting, is released when the total rises above Ŝ (`reserve_release`, default 40, untuned) and goes back when it falls below 0.8·Ŝ.
    - While counting, a pool member is offered only count tasks, if one waits. The reason line reads `Cycle count · reserve pool · total stimulus 12 below 40`. **(6 Dec)** A count queued by an anomaly flag comes first, then the oldest.
    - A pool that can't fill (R above the qualifying people, a member absent, no count work) leaves the dispatcher working as before, so it never waits for count work that won't come.
    - On `peak` at seed 0 the pool took 37 counts this way.
  - **Fairness:** at most 3 heavy tasks in a row, with breaks respected. "Heavy" means pallet tasks, plus pick lists over a weight threshold, where weight classes are assigned synthetically to SKUs.
    - **How (my call, 5 Dec).** Heavy tasks are replenish, putaway, unload and load, plus pick lists over `heavy_list_kg` (25 kg). Each SKU's unit weight is 0.5, 2 or 8 kg, with shares of 60%, 30% and 10%, drawn once from a fixed seed, so the warehouse is the same in every run. At these weights about half of all pick lists are heavy.
    - The system counts each person's heavy tasks in a row, and a light task or a break resets the count. After `heavy_cap` (3), Swarmshift offers a light task the person can take if one waits, and heavy work otherwise, because idling while work waits would raise KPI 1. The reason line adds `fairness: 3 heavy in a row`.
    - A heavy task that would end after the shift is not offered while other work waits (`fairness: shift ends soon`).
    - The baselines have no cap. The summary counts tasks and heavy tasks done by worker group under every policy (§5.6).
  - **Reason line,** logged with the full score vector. Example: `Replenishment · 12 waiting · oldest 18 min · P 0.81 (next: Pick 0.64)`.
- **Aisle controller**
  - A soft cap k\* on the observed occupancy of each aisle: the gate is closed while the aisle holds k\* or more checked-in pickers, and open below that. An earlier draft said "closes at k\*, reopens at k\*−1"; with whole-number counts that is the same single level, so there is no hysteresis band **(3 Dec)**.
  - When a picker's next aisle is at the cap, its list is re-sequenced so that aisle comes later. If no other aisle remains, the picker is held at the entry for up to T_hold and then admitted.
  - Re-sequencing is decided when the picker sets off for its next aisle. If the gate closes during the walk, the picker waits at the entry for up to T_hold, and that gate hold counts as blocked time. Deciding only at set-off stops a picker bouncing between two aisles **(my call, 3 Dec)**.
  - **Detours (my call, 11 Dec).** A picker held at an entry, at a truck or back-out gate or a closed one with hold time left, goes on to the first aisle left on its list that is open by then, and comes back later. A list detours from each aisle at most once, so the bouncing that deciding at set-off prevents still can't happen. Measured on `peak`, training seeds 120 to 127: of Swarmshift's 845 blocked minutes, pickers held at closed gates were 61, pickers held while a truck worked an aisle 208, and trucks waiting for pickers to clear 184. Raising k\* from 3 to 6 moved blocked time by under 2 points. With detours, blocked time against FIFO went from −6.9% to −24.5%.
  - **k\* 2 and T_hold 0 (my call, 11 Dec).** With detours, a closed gate costs little, so a lower cap pays off in less queueing in the lanes. On training seeds 128 to 143, with detours: blocked −22.4% at k\* 3 and a 60 s hold, −27.7% at k\* 2 and none; idle and on-time about level. These are the defaults. With no hold the cap only re-sequences lists, and Optuna still tunes both.
  - **What the gate can't fix.** Trucks waiting for an aisle to clear count as blocked time. A truck that books the aisle from when it sets off cut them by 80 minutes, but added 170 minutes of idle time: the trucks and drivers finished sooner and then sat free while work the WMS had not yet exported waited, which KPI 1 counts. It is not built.
  - **Time separation:** a truck enters an aisle only when it has no observed pickers. The gate holds new pickers while a truck waits or works there.
  - **Gate priority (my call, 5 Dec):** `backout`, then `truck`, then `closed`, then `open`. A truck counts from its arrival at the entry until it leaves the aisle. Truck and back-out gates hold pickers with no T_hold limit, and are re-checked on every change on the floor.
  - **Driver's check:** at the entry, the driver looks down the aisle before going in, as drivers do today. This check uses the true state. If the observed state said the aisle was empty but a picker is inside, the truck waits and a `safety_check` event records an unseen picker. Trucks and pickers therefore never share an aisle under Swarmshift, and the log counts how often the data alone would have got it wrong.
  - **Stale records (my call, 5 Dec).** The driver's check also covers the mirror case. If the data places pickers in an aisle that the driver sees empty, as after a lost check-out, the driver reports it, the system drops those records, and the truck goes in. The `safety_check` event lists them as `stale`, and they are not unseen-picker catches. Without this, a truck waited for good on a stale record, pickers queued behind the truck's gate, and on `scans20` Swarmshift finished 50 of 785 pick lists. With it, it finishes 495 at seed 0, after 54 such reports.
  - Back-out after T (§5.2).
- **Overflow placer**
  - Applies when an inbound pallet has no bulk slot.
  - It chooses between larder (one slot near the SKU's forward zone) and scatter (split across zones). The score is the travel saved, minus a congestion cost, minus stock-out risk.
  - Candidate slots are scored by forecast zone demand and crowding.
  - The baselines put overflow in the nearest free slot to the dock, measured from its staging lane to the slot's aisle entry.
  - **How (my call, 5 Dec).** An aisle's load is the pickers seen inside, the trucks there and the waiting pick lists that visit it. The larder slot is the free overflow slot nearest the SKU's recorded face, by reach-truck travel from the slot's aisle to the face's, then lower load. The travel saved is the travel to the face from the baselines' slot, less the travel from the larder slot.
  - Congestion and stock-out risk are one term, `overflow_congestion_s` (30 s, untuned) × the larder aisle's load: a busy aisle makes the truck wait for pickers to clear, and the face can run out meanwhile. Zone demand is the waiting pick lists, and **(6 Dec)** with the forecaster on, the pick lists it forecasts for the next 30 minutes times the share of the shift's visible lists that visit the aisle.
  - If the saved travel is at least the risk, the pallet goes to the larder slot. If not, it is split between the two free slots, in different aisles, with the lowest load, then travel. With one free slot, or every free slot in one aisle, it takes the larder slot. The putaway lifts once and lowers at each slot, and each part feeds one replenishment.
  - A `place` event records the slots, the rule (`nearest`, `larder` or `scatter`) and the reason, such as `larder by A02: saves 2 s a replenishment, risk 0 s`.
  - The larder aims at the faces recorded at shift start, because the observed state carries no records. After a count fixes a swapped pair, it still aims at the old face for those SKUs.
  - A replenishment whose overflow pallet sits before its face in the same lane is one pass down the lane, under every policy.
  - **Measured (seed 0).** With the untuned 30 s, Swarmshift scattered all 40 overflow pallets on `peak` and 37 of 43 on `normal`. Waiting lists give every aisle a load, and the risk outweighs the few seconds a larder slot saves. Optuna tunes this cost too (§5.7).
- **Location hint.** For SKUs the anomaly detector has flagged, the pick goes to the last-scanned location instead of the recorded face. The baselines always use the recorded face.
  - **How (my call, 6 Dec).** A flag sets the hint only when the scan's location is not the SKU's face in the records at the tick, and a later scan of the SKU moves the hint with it. A flag also queues one count of the scanned face, unless one is already queued or a count has fixed the record since the scan.
  - **The displaced SKU (my call, 11 Dec).** A flag that hints SKU X to face G also hints the SKU the records place at G to X's recorded face, unless it has a hint of its own: it can't be at G too, and the likeliest place for it is the face X left. Every wrong record in the simulation is a swapped pair (§5.3), so there the inference is always right; on a real floor it holds only for swaps, and a wrong guess costs the search the picker would make anyway.
  - **Live lists (my call, 11 Dec).** Under Swarmshift, a list out on the floor is a handheld list, not a printout. Each time the picker sets off for an aisle, every line still owed goes to the face the system knows for it now: the hint, else the record, which a count may have fixed since the list was printed. A line that moves joins its new aisle's lines, or that aisle joins the end of the list. A line the picker found by searching stays where they found it. The baselines pick from the list as printed.
  - **Measured (11 Dec).** Of Swarmshift's wrong-location picks on `peak` (seeds 0 and 120), 65 to 77 a shift were first picks of a SKU no scan had yet shown to be misplaced, 11 to 12 first picks of a SKU whose swap partner was already flagged, and 14 to 16 picks from lists routed before their SKU's hint. On training seeds 128 to 143, the two rules took wrong-location picks against FIFO from −39.5% to −57.4%, and blocked time from −27.7% to −37.7%, because each wrong pick is a 3-minute search standing in a lane. The first picks need counts that get there first; a list stays visible a median of 30 minutes before such a pick, but two counters make about 180 counts a shift.

### 5.6 KPIs

All four KPIs are measured on the true state.

1. **Idle-while-queued minutes**
   - Counts time a person is free and at least one task they're licensed for is waiting unassigned. Time on a break doesn't count. Time in the reserve pool doing counts doesn't count either, because that is work.
   - Counts time a vehicle sits parked while a task needing it waits. A down vehicle is not idle, and nor is an absent person **(5 Dec)**.
   - People and vehicles are reported separately and as a total.
   - Under FIFO this captures "free, while work they're licensed for waits outside their role". That is the interview finding and the honeybee point.
2. **Aisle-blocked minutes per shift.** Time movers want to move along their route but can't. It includes:
   - waiting behind an occupied slot
   - waiting at an aisle entry
   - waiting for a truck to clear
   - **gate holds**

   Re-sequencing is not blocked time. Gate holds are included so Swarmshift can't shift blocking into holds and call it a reduction.
3. **Share of orders meeting the dispatch cut-off:** orders loaded before their truck departs, divided by orders due that shift.
4. **Picks that start at a wrong recorded location:** pick visits to a face where the SKU isn't. The baseline is peak FIFO with wrong locations and no flags. Each is a `pick` event with `wrong_location: true`, and the summary counts them as `wrong_location_picks` **(5 Dec)**.

**Also reported:**
- lines per hour
- travel distance
- task counts and heavy-task share by worker group (the fairness check in 03 Build). The summary carries them as `groups`: tasks done and heavy tasks done for the permanent and temporary groups **(5 Dec)**.
- unseen-picker catches: how often Swarmshift's driver check stopped a truck that the observed state would have let in. Shown in scene 7 as a limit of the data. The summary carries them as `unseen_picker_catches` **(5 Dec)**.
- the forecaster's error (MAE) against a moving average
- the anomaly detector's precision and recall against the injected ground truth, and against a fixed-rule filter
- **overtime hours:** the person-hours needed after 14:00 to clear the work due that shift, at the policy's own end-of-shift rate, priced at a labelled LKR wage assumption. This is the impact figure for scene 6 **(my call)**. It is a simulated figure and is always labelled that way. The brief forbids presenting it as a real-world saving.

**How the grid measures them (my call, 6 Dec).** Every figure comes from the run's log alone (`swarmshift.grid.metrics`).
- Lines per hour counts lines picked at their true face. A visit to a wrong record is KPI 4, not a line.
- Travel distance is reported twice: walking (people) and driving (vehicles), in km along the layout's node positions.
- Heavy share is heavy tasks over tasks done, per group. A group with no tasks has none.
- Unseen-picker catches are reported, and so are the stale check-ins the driver's check cleared (§5.4).
- Blocked share, for the Gue et al. check: blocked waits of people on foot over their time present less breaks. On foot means present and holding no reach or forklift licence. A driver's blocked waits are logged on the vehicle, so counting drivers' time would dilute a figure meant to sit beside picker blocking.
- Overtime counts pick work only: the unpicked lines of pick lists with a truck that shift, at the last hour's lines per picker, in picker-hours. Lists after the last cut-off are the next shift's work. With lines left and no picks in the last hour there is no pace, so there is no figure. `swarmshift report --wage-lkr X` prices it, labelled an assumption, until the team's wage figure is in (§8).

**Ablations (my call).** Two extra Swarmshift variants run across all six scenarios on the test seeds:
- **untuned defaults:** the "default beside tuned" comparison in scene 5
- **rules only, every model off:** shows what the ML adds

That is 120 more runs, reported beside the main grid.

**How (my call, 6 Dec).** `swarmshift grid --suite ablation` writes `ablation.json`. It runs FIFO and Swarmshift with all four models, then Swarmshift with each model switched off in turn (switching tuning off is the untuned variant) and with none (rules only), across the six scenarios on the test seeds: 420 runs. One variant per model, not the two named above, so each model's effect on the KPIs is measured alone. A variant without FIFO of its own is compared with the all-models variant's FIFO.

**How results are reported:**
- mean, standard deviation and min to max over test seeds 0 to 9, for each scenario and policy
- the targets, judged against FIFO on the peak day: −20%, −30%, +5 percentage points, −50%
- for the brief's two scenarios (§5.3), the four fields the brief asks for:

  | Field | What we write |
  | --- | --- |
  | Input | Scenario file, layout, staffing, order volume and seeds, with the assumptions labelled |
  | Baseline | FIFO on the same data and seeds |
  | Result | Swarmshift's KPIs beside FIFO's: mean and spread |
  | Metric | The KPI definitions above, measured on the true state in simulation, and their limits (assumed task times, synthetic demand) |
- the command that reproduces each table, printed under it

**How (my call, 6 Dec).** `summary.json` holds every run's figures, then for each scenario, variant and policy the mean, sample standard deviation, min, max and how many seeds measured it. Each policy is compared with FIFO in the same scenario on idle, blocked, on-time, wrong-location picks, lines per hour and overtime: the change in the mean (relative, or in points for on-time), and on how many seeds it beat FIFO's run with the same seed. A FIFO mean of 0 gives no relative change. The targets are Swarmshift against FIFO on peak, met or not on the means, with idle judged on the total. Numbers are rounded to 4 decimals and nothing in the file records when or how fast it ran, so the same code gives the same bytes. The file states that its figures are simulated on synthetic data, and says what each metric is, so the KPI board (§5.10) needs no copy of the definitions. `swarmshift report FILE` prints the tables in markdown with the reproducing command under each. `swarmshift log schema --summary` writes its JSON Schema, and CI checks the generated TypeScript types as it does the log's.

**How (my call, 6 Dec), in the report and the README.**
- `swarmshift report` prints the main suite's brief section first: the four fields for each of the two scenarios, the input read from the scenario file. For the ablation it prints what each model adds: every headline KPI with the model against without it, pooled over the scenarios as `swarmshift keep` pools them, with the seeds better and worse and the verdict from `models.json`.
- The three summaries are committed in `results/`. They are a few hundred kB with no replay logs, so the rule that nothing large is committed (§5.9) still holds. `swarmshift report --readme results` prints the README's Results section from them.
- **(11 Dec)** `swarmshift refresh` reruns them in one command, in the order the results depend on each other: the ablation, `swarmshift keep`, the main and sensitivity grids, the copy into `results/`, the README block (replaced between its markers), the notebook, and last the check the tests make. `--tune` retunes first; `--check` runs the check alone, for results made on another machine and copied back.
- Tests hold the README to that output, and check each committed run's params hash against what the current data, parameters and models give it. A changed input therefore fails until the grid is rerun. A code change that alters behaviour shows in the golden logs instead, and regenerating them is the cue to rerun the results.

### 5.7 Machine learning

**The four models**

- **Task-arrival forecaster (LightGBM)**
  - Predicts how many tasks of each class arrive in the next 30 minutes.
  - Features: time of day, scenario day type, arrivals per class in the last 15, 30 and 60 minutes, and the open order backlog.
  - Feeds the d term of the stimulus.
  - Baseline: a moving average of the last hour.
- **Task-time model (LightGBM)**
  - Predicts task duration from task class, SKU class, aisle, path length and aisle occupancy at the start.
  - All policies use it for time estimates.
  - Falls back to standard times.
- **Scan anomaly detector (scikit-learn IsolationForest)**
  - Features for each scan: distance from the recorded face, time since that SKU was last scanned, duplicate count, and count mismatch against recent picks.
  - A fixed rule (SKU scanned outside its zone) and the model both see every scan. A scan is flagged if either one fires. Precision and recall are reported for the rule alone, the model alone and both together, which shows what the model adds **(my call)**.
  - A flag triggers the location hint and a cycle-count task.
  - Scores scans, never people.
- **Optuna tuner.** Tunes θ base, ξ, φ, a, b, c, d, λ, k\*, T, T_hold, R and Ŝ, and since 5 Dec the overflow congestion cost (§5.5).

**How (my call, 6 Dec)**
- **Switching models.** A run names any of `forecaster`, `task_times`, `anomaly` and `tuned` (`swarmshift run --models`, and `models` in an API request), or by default uses the ones `swarmshift keep` kept. The forecaster, the detector and the tuned values act only under Swarmshift; the task-time model serves every policy's estimates. A run asked for explicit models gets a run id suffix `-k` and their initials (`-kaftp`, or `-k0` for none). The log header lists the models and their file hashes.
- **Forecaster.** One LightGBM model with a Poisson objective over five classes: pick, replenish, putaway, unload and load. Counts are left out, because the sweep releases them as they are taken, so there is nothing to forecast. An arrival is a task becoming visible. It predicts at each WMS export tick (every 5 minutes) from: the class, minutes since midnight, the day's planned lines per hour (the scenario's rate times the order volume, or an imported file's lines over the shift), the class's arrivals in the last 15, 30 and 60 minutes, pick arrivals in the last 60, and the open pick-list backlog. The baseline is the last hour's arrivals halved, and early in the shift the arrivals so far scaled to 30 minutes.
- **Task-time model.** LightGBM predicts the time a task takes beyond its standard time, from assignment to done, so it learns congestion, searches and fetching a vehicle. The log's start of a task is its assignment, so the target also holds travel to the start beyond the standard travel. Features: class, lines, aisles visited, standard time, path metres, the people checked in at its first aisle (up to 6), that aisle's place on the floor (0 to 1), the mean velocity rank of its SKUs, and heavy. An estimate is never below 1 s.
- **Anomaly detector.** At each export tick it scores the SKU scans that arrived since, in time order. Features: metres from the scanned slot to the SKU's slot in the records as they stood when it was scanned, log1p of seconds since that SKU's last arrived scan, copies of the same scan in the last 5 s, and the units a count is off the stock book. The book holds the true units, because picks and refills are recorded as they happen, so only an injected count error puts a count off it. The rule fires when the scan's aisle is not the recorded face's aisle. IsolationForest has 100 trees of 256 samples, `random_state=0`, and a contamination equal to the share of labelled scans in training. The fitted trees are copied to numpy arrays, which score a scan in microseconds; tests pin them to scikit-learn's scores.
- **Tuning.** Optuna's TPE sampler with seed 0 runs 200 trials, with the defaults as trial 0, on training seeds 120 to 127 across the six scenarios, with the models that passed their offline tests switched on. Each scenario's figures are its seeds' means, and each FIFO denominator is at least 1 minute (or 1 pick), so FIFO scores 3 (2 before 11 Dec, when the objective had no wrong-location term). Ranges: θ primary 1 to 15, θ other 5 to 30, ξ 0 to 3, φ 0 to 2, a 0 to 3, b 0 to 2, c 0 to 5, d 0 to 1, λ 0 to 2, k\* 1 to 5, T_hold 0 to 180 s, T 30 to 300 s, R 0 to 4, Ŝ 5 to 150 and the overflow congestion cost 0 to 120 s. The offline test: the best trial beats the defaults on check seeds 102 to 111, which the search never saw. Deviation (10 Dec): the search first ran on seeds 100 and 101, as planned; its best trial was 27% better than the defaults there and no better on the check seeds, as two seeds' noise outweighed the parameters, so it reran on eight.
- **Keep or drop.** `swarmshift keep ablation.json` keeps a model that passed its offline test and with which Swarmshift beats Swarmshift without it, seed by seed on the test seeds, on at least 8 of 10 seeds on one headline KPI (idle total, blocked, on-time share, wrong-location picks, each pooled over the six scenarios: minutes and picks add up, on-time shares average) while losing on 8 of 10 on none. It writes the verdicts and the kept list to `models/models.json`, which the API serves at `GET /api/models` and the deploy copies to `runs/models.json`.

**Data split**
- Training and tuning use seeds 100 to 149. Test seeds 0 to 9 are never used for either.
- The forecaster and the task-time model train on FIFO runs from the training seeds, across all six scenarios.

**Optuna objective**
- The mean over the six scenarios of (idle ÷ FIFO idle) + (blocked ÷ FIFO blocked) − (cut-off share − FIFO cut-off share) ÷ 5 percentage points **(my call)**.
- **(11 Dec)** Plus wrong-location picks ÷ FIFO's wrong-location picks. Without that term the search of 10 Dec traded them away: its best trial added 4.1 on-time points and 7.4% more wrong-location picks, and `keep` dropped it.
- **Measured (12 Dec).** The search with the new term passes its check (seeds 102 to 111: −0.533 against the defaults' 0.618). `keep` still drops it: on `peak`, test seeds 0 to 9, the tuned values took idle from −20.3% to −23.2% against FIFO, blocked from −33.8% to −44.8% and on-time from +8.8 to +15.5 points, but wrong-location picks from −55.0% to −52.7%, worse on 9 of 10 seeds. The term weighs the six scenarios' means, so a search can still trade `peak`'s wrong picks for gains elsewhere. The keep rule is not changed to let it through: it runs on the test seeds, and loosening it after seeing them would be choosing on them.
- Budget of about 200 trials **(my call)**.

**Measured k\*.** Throughput against occupancy is measured for each aisle in FIFO runs. That measured flow-density curve is plotted in the notebook and in scene 3, next to the k\* that Optuna picked. **(6 Dec)** `swarmshift train` measures it on the `peak` training runs: the time each aisle spends at each number of people on foot, and the picks made at it. The peak is taken over levels seen for at least one aisle-hour.

**Packaging**
- Model files go in `models/`. `swarmshift train` and `swarmshift tune` rebuild them reproducibly.
- With every model switched off, the forecast term is 0, standard times are used, and there are no flags.

**Keep or drop each model (decided 2 Dec)**
- Each model must beat its simpler alternative on the test seeds:
  - forecaster: lower MAE than the moving average;
  - anomaly detector: rule plus model finds more than the rule alone;
  - tuned parameters: better than the untuned defaults.
- It must also move a KPI in the rules-only ablation (§5.6).
- A model that fails either test is dropped from the demo, and the report says so in one line. It is never claimed as a benefit.
- Scene 5 (the forecast strip and tuned values) is recorded only if a model shows a measured gain.

**Measured (6 Dec)** (`uv run swarmshift train`, FIFO runs on seeds 100 to 149, tested on seeds 0 to 9; in simulation, on synthetic data):
- forecaster: mean absolute error 2.20 arrivals in 30 minutes, against 9.11 for the moving average. Passes.
- task-time model: mean absolute error 73.4 s, against 91.9 s for standard times. Passes.
- anomaly detector: rule plus model find 12,081 of 12,472 injected errors (recall 0.97, precision 0.82); the rule alone finds 9,467 (recall 0.76, precision 1.0). Passes.
- flow density on `peak`: picks an hour in an aisle rise from 48 with one person on foot to 121 with six. Seven or more were seen for under 3 aisle-hours.
- tuning (`uv run swarmshift tune`, 10 Dec): 200 trials with the three models on, seeds 120 to 127; the defaults score 0.6350 against FIFO's 2, the best trial -0.2712 (k\* 5, T_hold 3 s). On check seeds 102 to 111 the best scores -0.3081 and the defaults 0.6315. Passes. (On seeds 100 and 101, 7 Dec, the best scored 0.6321 on the check seeds against the defaults' 0.6315 and failed.)
- keep (`swarmshift grid --suite ablation`, then `swarmshift keep`, 10 Dec; seeds pooled over the six scenarios): the anomaly detector is kept, with less blocked time, more orders on time and fewer wrong-location picks than Swarmshift without it on 10 of 10 test seeds. The tuned parameters are dropped: they add 4.1 on-time points on 10 of 10 seeds but 7.4% more wrong-location picks on 10 of 10, and the objective does not weigh wrong-location picks. The forecaster is dropped for more idle time on 9 of 10, and the task-time model as no headline KPI is better on 8 of 10. Runs use the anomaly detector alone, with the default parameters.
- tuning (`uv run swarmshift refresh --tune`, 12 Dec, with detours, k\* 2, T_hold 0, live lists and the wrong-location term): 200 trials with the three models on, seeds 120 to 127; the defaults score 0.6380 against FIFO's 3, the best trial −0.5133 (k\* 4, T_hold 90 s). On check seeds 102 to 111 the best scores −0.5328 and the defaults 0.6175. Passes.
- keep (12 Dec): the anomaly detector is kept, as before, and the forecaster now too, with less blocked time and more orders on time on 10 of 10 test seeds. The tuned parameters are dropped for more wrong-location picks on 9 of 10 seeds (§5.7), and the task-time model as no headline KPI is better on 8 of 10. Runs use the anomaly detector and the forecaster, with the default parameters.

### 5.8 Event log: the contract between the simulation and the viewer

**Format**
- One gzipped JSON file per run.
- It is self-contained, so the viewer never needs another file.

**Header**
- schema version, run spec (scenario, policy, seed) and `params_hash` (policy, seed and the exact scenario, layout and assumptions file contents, plus since 5 Dec every base scenario, the demand profile and any imported CSV)
- **No git SHA in the log:** it would change the golden log on every commit and break byte-identical reruns. The SHA belongs in the run index or release notes instead.
- **Parameters and overrides** join the header when overrides exist (a 1.x addition, below).
- the full layout
- the assumptions in force
- the agent list: id, kind, licences, group

**Events,** sorted by time:

| Type | Fields (sketch) |
| --- | --- |
| `move` | agent, t0, t1, path (node ids), at constant speed; a leg ends wherever the mover stops |
| `wait` | agent, t0, t1, reason: `slot` / `entry` / `truck` / `gate` / `assignment` |
| `task_created`, `task_visible` | task, class, details; visible = first appears in the observed state |
| `assign` | task, agent, policy, reason text, score vector (P for each class, stimuli, thresholds), or the cost row for Hungarian |
| `task_start`, `task_done` | task, agent |
| `pick` | agent, sku, face, wrong_location |
| `scan` | agent, kind, location, missing (true scans are logged even when the system never sees them) |
| `flag` | scan, score, rule or model, hint, count |
| `gate` | aisle, state: `open` / `closed` / `truck` / `backout` |
| `safety_check` | aisle, truck, pickers the observed state missed (Swarmshift's driver check), and stale records it cleared |
| `override` | spec, applied or rejected |
| `vehicle` | id, state: `taken` / `parked` / `up` / `down` / `reported_down`, driver |
| `handle` | agent, task, node, t0, t1, action: `lift` / `lower` / `count` / `load` / `unload` |
| `truck_arrive` | dock, pallets |
| `truck_depart` | dock, cut-off, orders on time, orders late |
| `task_cancelled` | task, reason (a truck left, or no free space) |
| `place` | task, SKU, slots, rule: `nearest` / `larder` / `scatter`, reason |
| `forecast` | every 5 minutes: predicted, baseline and actual arrivals per class |
| `kpi` | every 60 s: running totals of all KPIs |

**One source of truth**
- The log is defined once, as pydantic v2 models in `swarmshift.log`.
- `swarmshift log schema` exports JSON Schema. `bun run gen:types` in `web/` turns it into TypeScript types with json-schema-to-typescript.
- CI fails if the generated types are out of date.

**Versioning**
- Semver. v0 during the thin path. **v1.0.0 frozen on 30 Nov 2026.**
- Changes after that are additive (minor versions) unless the team agrees otherwise.
- **Rule for 1.x additions:** a new field is nullable with a default of `None`, and the viewer treats a missing or null value the same way (`== null`). A 1.0.0 log has no such field, but the generated TypeScript marks defaulted fields as required. Planned additions: `pick.face`, `pick.wrong_location`, header parameters and overrides, all in 1.4.0.
- **1.1.0 (2 Dec):** `header.params` with the order volume. **1.2.0 (3 Dec):** `gate` events with the states `open` and `closed` (`truck` and `backout` come with trucks), and `header.params.policy`, the policy's resolved parameters.
- **1.4.0 (5 Dec):** data quality. New `scan` events (kind, location, `missing`, and ground-truth `truth` labels `wrong_location`, `mismatch` and `duplicate`) and `override` events (applied or rejected, with a reason). `pick` gains `face` and `wrong_location`, wait reasons gain `break` and `radio`, agents gain `absent`, and `header.params` gains `absent_pct`, `scans_missing_pct` and `overrides`. KPI events and the summary carry `wrong_location_picks`, and the summary `unseen_picker_catches`.
- **1.3.0 (5 Dec):** every task class. New events `handle`, `vehicle`, `safety_check`, `truck_arrive`, `truck_depart` and `task_cancelled`, and the gate states `truck` and `backout`. `task_created` gains node, SKU, due time and dock. The layout gains dock, staging, parking and reserve nodes and its overflow slots. Vehicles are agents with a null group. KPI events and the summary split idle time into people and vehicles, and carry orders on time and late.
- **1.5.0 (5 Dec):** demand and scenarios. New `place` events, `header.params.orders_file`, `summary.groups` (tasks and heavy tasks done by worker group) and `safety_check.stale`.
- **1.6.0 (6 Dec):** the sensitivity check. `header.params` gains `task_time_pct` and `staff_pct`.
- **1.7.0 (6 Dec):** the models. New `flag` events (the scan's time, agent, kind, location and SKU, whether the rule and the model fired, the model's score, the hint and the count queued) and `forecast` events (each export tick: predicted, baseline and actual arrivals per class over the horizon). `header.params` gains `models` and `model_files`, the names and file hashes of the models a run used.

**Size budget**
- About 5 MB gzipped per full-shift replay log.
- **Measured 30 Nov 2026** (`data/scenarios/size-probe.yaml`: the 20-aisle floor, 24 pickers, 8-hour pick-only shift, FIFO): **336 KB gzipped** (3.4 MB raw, 22,857 events), and **6.5 s** wall time on a laptop including uv start-up. Both are well inside budget, so replay logs cover the whole shift, with no time window.
- **Measured 5 Dec 2026** (`data/scenarios/peak.yaml`, every class of work): 435 to 554 KB gzipped, and 3.3 s (FIFO) to 10.9 s (Hungarian) wall time.
- **Measured again 5 Dec 2026, with scans, wrong records and breaks** (seed 0): 610 to 741 KB gzipped, and 2.5 s (FIFO) to 10.9 s (Hungarian). With 15% absent, 20% of scans missing and RT3 down from 09:30 to 11:30: 511 to 617 KB, and 2.3 to 9.1 s.
- **Measured 5 Dec 2026, on UCI demand at the calibrated volumes** (seed 0, one run at a time): `peak` 624 to 727 KB gzipped, and 2.1 s (FIFO) to 3.7 s (Hungarian). Across all eight scenarios and four policies: 393 to 728 KB, and 1.3 to 4.5 s (Hungarian on `large`).

**Determinism**
- Each source of randomness gets its own stream from `numpy.random.SeedSequence.spawn`: arrivals, task times, scan drops, absences, tie-breaks and wrong-location sampling, and since 5 Dec duplicate scans and count mismatches. New streams are only ever appended, so existing ones keep their draws.
- An override at time t therefore leaves everything before t identical, which is what branching depends on.
- Tests check both byte-identical reruns and an identical log prefix up to the override time.
- **Scope of the guarantee (my call).** Byte-identical means on the same machine with the same lockfile. Across machines, the tiny golden logs must match on Linux and on Windows in CI. That catches drift between platforms without promising it for every run.
- **How it's kept:**
  - times are written to the log rounded to milliseconds
  - LightGBM inference runs single-threaded with `deterministic=True`
  - **(7 Dec)** a scan's anomaly flag is decided on its summed tree depth, additions in a fixed order, never on the score: NumPy computes the score's power with different code on CPUs with and without AVX-512, and scans with the same features score exactly at the threshold, so a flag decided on the score differed between machines. A test runs a seed with such a scan with NumPy's AVX-512 code on and off.
  - the Python hash seed is fixed
  - no decision iterates over an unordered set
- **Branching never mixes machines.** The server that computes a branch also computes its base run (or has it cached), and the viewer switches to that pair.

### 5.9 Run modes, CLI, API and hosting

**CLI**
- `swarmshift run --scenario peak --policy swarmshift --seed 3 [--set staff_absent=0.2 ...] [--overrides file.yaml] -o out.json.gz`
  - **(my call, 5 Dec)** `--set` takes `staff_absent` and `scans_missing` (0 to 0.5) and `orders` (0.5 to 2), each a share that replaces the scenario's, in whole percentages. `--overrides` is a YAML list of overrides. An unknown key, a value out of range, or an override that doesn't fit the scenario exits 2 and names it.
  - **(5 Dec)** `--scenario` takes a name in `data/scenarios` or a file. A scenario it can't find exits 2 and lists the names it has.
  - **(my call, 5 Dec)** `--orders export.csv [--locations locations.csv]` replaces the generated orders (§5.3). A file that doesn't fit exits 2 and names the row and column, and so does `--orders` with an order volume other than 100%.
- `swarmshift grid`
  - Runs all 6 × 4 × 10 = 240 runs in parallel processes and writes `summary.json`.
  - Writes full replay logs only for seed 0 of each scenario and policy pair (24 logs).
  - **(my call, 6 Dec)** The six are normal, peak, absent15, scans20, spike and breakdown. `faults`, `large` and the size probe are demo or timing scenarios and stay out. `--suite sensitivity` runs the §5.12 check into `sensitivity.json`, with no logs. `--runs DIR` (default `runs`), `--seeds 0-9`, a repeatable `--scenario` and `--policy`, `--scenarios DIR` and `--workers N` match `run`, `serve` and `index`. Logs and `index.json` go into the runs folder only once every run has finished: a failed run stops the grid, names itself, exits 1 and leaves the folder as it was. Workers start from a fork server, because forking a process with threads (the API server, the demo) can deadlock. The worker count never changes the output.
  - **Measured (6 Dec, 4 cores):** the 240 runs take 7 min and the 120-run sensitivity check 4 min. `summary.json` is 263 KB, `sensitivity.json` 134 KB, and the 24 seed-0 logs 14.9 MB together, the largest 728 KB. The demo's 8 runs take about 15 s.
  - **(my call, 6 Dec)** `--set task_times=0.8` and `--set staff=1.2` (0.5 to 2) scale a run for the sensitivity check, and its id gains `-t80` or `-s120`. Task times are the mean pick time, the reach truck's and forklift's handling, the count time and the search penalty; speeds, the radio-in and the breakdown report stay, and the policies' estimator sees the scaled times. Staffing scales each cohort of one role and group to the nearest whole number, at least 1: the first by id stay, and extra people copy the cohort's members under new ids after the highest. Vehicles stay as they are. The API doesn't take these.
- `swarmshift data fetch` and `swarmshift data build` (the demand profile, §5.3), `swarmshift train`, `swarmshift tune`, `swarmshift log schema`
- `swarmshift serve` starts FastAPI, serving the built viewer and the API.
- `swarmshift demo` is the reviewer path:
  1. If there are no precomputed runs, it runs a small subset: peak and scans20, all four policies, seed 0. **(6 Dec)** It runs them through the grid runner, so it writes their `summary.json` too, and opens `peak-fifo-0`.
  2. It serves the viewer and the API.
  3. It opens the browser.

  It uses `web/dist` if present. Otherwise it downloads the built viewer from the latest GitHub release **(my call)**.

**API (FastAPI)**

| Route | What it does |
| --- | --- |
| `GET /api/health` | health check |
| `GET /api/runs` | list precomputed and cached runs |
| `GET /api/runs/{id}` | return a log |
| `GET /api/options` | the scenarios, policies and parameter bounds a run may use |
| `POST /api/runs` | submit a run spec, get a job id |
| `GET /api/jobs/{id}` | job status, then the run id |

- **`POST /api/runs` is the core of the hosted prototype.** The brief marks the prototype on the mechanism running from the link, so the hosted link must run the real simulation on a reviewer's input, not only replay saved runs (decided 2 Dec). It is built before the KPI board and director mode.
- One run at a time, from a queue. Results are cached by parameter hash.
- Parameters are bounded: seeds 0 to 999, absence 0 to 50%, missing scans 0 to 50%, order volume 50% to 200% of the scenario's (so a reviewer can try the brief's "30% more orders") **(my call)**, one shift, at most 20 overrides.
- **(my call, 5 Dec)** `POST /api/runs` takes `absent_pct`, `scans_missing_pct` and `overrides`, and checks the overrides the way a run does, answering 422 when they don't fit. A run is named after what it changes: `tiny-fifo-3`, then `-o130` for the order volume, `-a15` for absence, `-m20` for missing scans and `-x` with 8 hex digits of the overrides' hash.
- CORS allows the hosted viewer's address.
- **Branching** is a normal `POST /api/runs`: the original spec plus one more override at time t. If the base run isn't cached, the API computes it too, and it returns both ids.

**Three viewer modes,** detected when the viewer loads:
1. **Logs only:** the hosted precomputed runs, or a file the user opens or drags in.
2. **Local API,** through `swarmshift demo` or `serve`.
3. **Hosted API.** This is the mode evaluators get from the prototype link. If the API doesn't answer, the viewer shows "waking the server", keeps playing precomputed runs, and hides the what-if and override controls until the API responds.

**Hosting and deployment (GitHub Actions)**
- **Viewer:** a static build on Cloudflare Pages, with the replay logs, a `runs/index.json` and `summary.json` as static files. **(my call, 6 Dec)** The deploy job runs the 240-run grid into the build, so the hosted figures always come from the code it ships, and nothing large is committed.
  - Cloudflare instead of Vercel **(my call)**: its free plan has no non-commercial limit, which matters if the proposal's pilot goes ahead.
  - Pull requests from the repo get preview deployments.
- **API:** a free Docker web service on Render **(13 Dec: Hugging Face no longer runs Docker Spaces on free CPU)**. Free means 0.1 CPU and 512 MB, a sleep after 15 minutes without a request, and about a minute to wake.
  - `render.yaml` at the repo root is the Blueprint. Render builds `deploy/api/Dockerfile` from the repo root and deploys a commit on `main` once all its checks pass. CI's `api-image` job builds the same image and runs a peak shift and the server inside it.
  - Measured 13 Dec on a laptop: one run peaks at about 200 MB, so one job at a time fits in 512 MB.
  - Its CORS allows the Pages address (`SWARMSHIFT_CORS_ORIGINS`, set in Render).
  - `docs/deploy.md` walks through the accounts and settings.
- **When deploys run:** pushes to `main` deploy both: the viewer from CI's `deploy-viewer` job, the API by Render once CI passes.
- **Releases:** the built viewer is also attached to each GitHub release (tag `v*`), so `demo` can download it. This comes in a later plan.
- The team accepted the risk that the hosted API is asleep when a judge clicks. Since the hosted run now carries the prototype marks, that risk is reopened in §8.
- **The prototype link** in the README and the report is the Cloudflare Pages address of the viewer. It needs no login, and the README says so, as the brief asks.

**Speed target.** One full peak shift runs in under 20 s on a laptop, so branching feels like a short wait **(my call)**. The hosted API runs on Render's free 0.1 CPU, so measure a full peak shift there too before the video is recorded, and show progress while a run computes.

### 5.10 Viewer

**Stack:** React, TypeScript, Vite and PixiJS v8 for the floor; Tailwind and shadcn/ui for the panels; visx for charts; Framer Motion for callouts. All built with bun. **(6 Dec)** shadcn/ui's Button, Card, Badge and Table are copied into `web/src/components/ui` in the viewer's palette, as shadcn/ui intends. Framer Motion is left out: director callouts fade with a CSS transition, and the spec calls animated callouts optional.

**Look:** a flat top-down view in the Figure 3 and proposal palette. A slight isometric tilt is a stretch goal only.

**Core**
- **Log loader:** fetch, file picker or drag-and-drop, gunzipped with `DecompressionStream`.
- **Clock:** play, pause, speeds from 1× to 120×, and scrubbing. A keyframe of the full state every 60 s of simulated time makes seeking fast. **(6 Dec)** No keyframes: every question about a time (where an agent is, what it is doing, a gate, the KPIs) is a binary search over that log's sorted spans, so a seek costs the same as a frame. On the peak log one frame's state takes under 20 µs. Two runs side by side share one clock that runs to the longer shift.

**Floor layers**
- aisles coloured by occupancy relative to k\*
- gates: green when open, red when closed, amber while a truck holds the aisle
- pickers as dots, trucks as rectangles
- task markers, docks and departing trucks
- **(6 Dec)** An aisle's colour counts the people on foot at its slots, the truth, against the run's `k_star` (Swarmshift's default, 3, for policies without one): none, below, at or over the cap. The gate shows what the scans told the system, so a gate left open at the cap shows a picker the scans missed. A waiting task (created, not yet assigned, done or cancelled) is a diamond beside its node in its class's colour; pick lists start nowhere in particular, so they are one count at the depot. An outbound truck stands at its dock from the previous departure there until its own, with its departure time; an inbound one from its arrival until the unload tasks made for it are done, with its pallets. Slots an overflow pallet was just put in are outlined for 5 minutes in the colour of the placer's rule.

**Panels**
- **Reason card** for a clicked worker, with their threshold curves. Drawn from the logged score vector, never recomputed.
- KPI strip
- forecast strip (scene 5)
- anomaly panel with location hints (scene 4)
- override cards (scene 7)
- **KPI board** across all 240 runs, from `summary.json` (scene 6)
- **(6 Dec)** The forecast strip and the anomaly panel draw the models' output, which the ML plan adds to the log, so they come with it. The reason card shows each class Swarmshift weighed (its logged P, s and θ) with its curve P = s²/(s²+θ²) on a shared stimulus scale, and other policies' logged scores as rows; clicking a vehicle explains its driver. The KPI strip shows each KPI so far with a sparkline on the whole shift's scale. The KPI board reads `summary.json` from `GET /api/summary/{suite}`, or `runs/summary.json` next to the viewer in logs-only mode. It shows the targets, each policy's mean against FIFO with the seeds it beat FIFO on, a dot per seed for the chosen KPI, and the command that reproduces it; with no summary it says to run `swarmshift grid`.
- **How (my call, 6 Dec, ML plan).** With `forecast` events the replay shows a forecast strip: one small chart per class over the shift, each on its own scale, with the forecast, the last hour's average and what arrived (shown once its 30 minutes have passed), and now as a rule. With `flag` events it lists the flags so far (time, SKU, location, rule or model with its score, the hint, the count) and rings each flagged face on the floor for 5 minutes. A run that used models shows the models card: each model's offline figures and verdict, and tuned values beside the defaults. A 1.6.0 log shows none of these. The board gains an Ablation tab with one view per scenario and a row per variant, and the run form a Models choice: kept, or off.

- **(8 Dec) The design system.** The viewer takes its tokens (colours in light and dark, type, radii, shadows), icons, logo and components from the team's Figma file (Nexus 2.0, Components page), and its layout from the Prototype screens. The KPI strip became four KPI tiles, one per Round 2 target, each with its sparkline, its change against FIFO on the same seed (base runs only) and its goal. The panels sit in an inspector with tabs: Live (KPI tiles, aisle capacity, events), Models (forecast, flagged scans, models), Branch (Overrides when the run can't be branched) and New run. The dispatcher lists the policy's latest calls and the tasks waiting. The reason card shows the policy's logged reason line, Swarmshift's s, θ and P for the chosen class and the worker's other classes, and can follow the worker. The timeline marks calls (overflow placements, overrides) in orange, alerts (flags, breakdowns, safety catches) in red and routine events in grey, and skips between them. A blocked agent (held at a slot, an aisle entry, a truck or a gate, the waits KPI 2 counts) has its own colour. Where the data differs from the Prototype screens (the speeds, the reason card's rows, the tiles), the Figma file was changed to match.
- **(8 Dec) Screen sizes.** From 1280 px: dispatcher, floor, inspector. From 768 px: the dispatcher becomes the inspector's Queue tab. Under 768 px (phones): the floor fills the screen and the panels open as a sheet over it from a Floor | Panels switch; picking a worker in the queue goes back to the floor with their reason card; the run's pickers move to a second row, the timeline's track to its own line, split panes stack, and the board's models drop below its figures. The Prototype page's phone section shows these.
- **(10 Dec) The floor's scale and the reason card, checked against Figma.** The floor is a schematic, as in the Prototype screens: each axis fills its side of the map, one stretched at most twice the other, so peak's 20 deep aisles fill the map's width rather than under 60% of it. A lane is a third of the aisle pitch on screen and each rack 22/72 of it (Figma's 24 and 22 px of 72), agent dots follow the lane, and every aisle is labelled where there's room. Figma draws 9 aisles; the viewer draws the run's own. Figma anchored the reason card beside the worker, but a replayed worker keeps moving, so the card stays docked under the map toolbar, on the half of the floor away from the worker when they are picked. Figma was changed to match, and its aisle labels now read A01 like the logs'.

**Split screen.** Two logs with the same seed, on one shared clock (scene 2). **(6 Dec)** `?run=a&vs=b`, or "Compare with" in the replay's header. Without `?run` the viewer opens `peak-fifo-0` when it is there; a run asked for that isn't there is named.

**Director mode.** `?scene=N` runs a scripted camera, speed, run selection and callouts from `web/src/director/scenes.ts`, so every take is identical. The brief doesn't score production quality, so director mode is for repeatable takes, not polish. Animated callouts (Framer Motion) and 60 fps capture are optional.

**(6 Dec)** A scene starts a little before a moment found in its log, not at a fixed time, so it still shows its event when the simulation changes:

| Scene | Runs | Starts at |
| --- | --- | --- |
| 1 | `peak-fifo-0` | the first aisle with more people than the cap, framed |
| 2 | `peak-fifo-0` beside `peak-swarmshift-0` | Swarmshift's first assignment after 08:00 that weighed two classes, with that worker's reason card open |
| 3 | `peak-swarmshift-0` | the first gate to close, framed, with the measured flow-density card |
| 4 | `faults-swarmshift-0` | the first vehicle down, with a callout on the first flag from then on |
| 5 | `peak-swarmshift-0` | 08:00, with what the kept models show and the models card; shown only when `models.json` keeps a model. **(7 Dec)** With the forecaster kept that is the forecast strip; with the anomaly detector alone, the flagged scans, and the first callout says which |
| 6 | the KPI board | peak, idle while work waits |
| 7 | `scans20-swarmshift-0` | the first unseen picker the driver's check caught, framed |
| 8 | `large-swarmshift-0` | 08:00 on the 40-aisle floor |

A scene whose run isn't in the folder says which run it needs and the command that makes it. `swarmshift demo` makes the runs for scenes 1, 2, 3 and 7; the deploy also runs `faults` (FIFO and Swarmshift) and `large` (Swarmshift) at seed 0 for scenes 4 and 8, outside the grid.

**What-if and override,** shown only when an API answers:
- **a run form** for scenario, policy, seed and bounded parameters (§5.9). This is the prototype's input step and is built first: the brief asks for "inputs, processing, outputs", and evaluators reach it from the hosted link
- **branching:** pause, drag a task onto a worker (or a vehicle onto a dock), and the viewer posts the branch request, then seeks to t in the new log
- **(6 Dec)** The branch request repeats the run's own settings and every override its header lists, plus the new one; the API drops repeats of the scenario's own overrides one for one, so each applies once and the run is named as without them. The override's minute is the paused one if the task was in the WMS before it, else the next (a task appearing at the override's moment isn't in it yet). A task list and worker picker do the same from the keyboard. Runs from an imported orders file, or with scaled task times or staffing, can't be branched, because the API can't remake them. The base then plays on the left and the branch on the right, from the override's minute. A refused branch shows the server's reason and the run keeps playing.

### 5.11 Notebook

`notebooks/rules_step_by_step.ipynb` covers:
- one dispatch decision: stimuli, thresholds, and the P curve with the chosen point
- one aisle-cap decision: occupancy, k\* and the re-sequenced list
- the measured flow-density curve against the tuned k\*
- the KPI table from `summary.json`

It runs from committed artifacts only and takes less than a minute.

**How (6 Dec).**
- `scripts/make_notebook.py` holds the cells and runs them into the notebook, which is committed with its outputs so it reads on GitHub. A test checks that the two match.
- The notebook runs `peak` under Swarmshift at seed 0 with the kept models, in memory, and reads `models/models.json` and `results/summary.json`.
- The dispatch decision is the first assignment after 08:00 that weighed two classes, the moment of scene 2. It shows each class's s, θ and P from the log, and the P curve for each.
- The aisle-cap decision runs Swarmshift's aisle controller on Fig 3's case at the run's k\*, because the log records gates and waits but not why a route changed. It then counts the run's gate closes and gate waits.
- A slow test runs it and checks it takes less than a minute.

### 5.12 Testing

**Tests first for the rules,** each on tiny hand-built floors where the right answer is obvious:
- lane blocking
- back-out
- trucks blocking a lane, and time separation
- the gate closes at the cap and opens below it
- the dispatcher: argmax, tie-breaks, reserve release and return, the fairness cap
- the observed state: export delay, missing scans, reported breakdowns
- every KPI counter

**Structural tests**
- a determinism test (byte-identical rerun)
- a branch-prefix test (identical log up to the override time)
- a policy-isolation test (policies cannot reach the true state)
- golden logs for the tiny scenarios in `tests/golden/`, so behaviour changes show up as diffs

**Sanity checks**
- FIFO's share of blocked time on the peak day, compared with the published 2–11% range (Gue et al.)
- a published sensitivity check: task times and staffing each at −20% and +20%, on the peak scenario, for FIFO, Hungarian and Swarmshift, over 10 test seeds (120 runs). It goes in a README table **(my call)**

**Viewer tests**
- bun's built-in test runner for the loader, interpolation and keyframe index **(my call: no extra test dependency)**
- one Playwright smoke test: load a golden log, seek to a time, take a screenshot
- **(6 Dec)** bun tests also cover the state at a time (occupancy, waiting tasks, trucks, KPIs, assignments), the board's figures, the reason card's classes and curve, branch requests and the scene anchors. Playwright also covers the board from a small tiny grid, split screen, the reason card, a branch and a refused one, and director mode.

**CI (GitHub Actions):** ruff, pytest on Linux and Windows, a typecheck, `bun test`, the check that the generated TypeScript types are current, and the Playwright smoke test. Deployment (CD) is covered in §5.9.

### 5.13 Build order

- **Mon 30 Nov: the thin path (done; PR #1).**
  - Tiny layout (2 aisles), 3 pickers, FIFO.
  - A real SimPy run writes the log, the viewer plays it, and `swarmshift demo` serves it.
  - Log v1.0.0 frozen on 30 Nov, and the replay-log size checked against the budget (§5.8).
- **From Wed 2 Dec, in parallel.** Milestones follow the 00 Start Here key dates:
  - **Simulation (Ravindu), 2 to 5 Dec:** full layout and lanes, vehicles, all task classes, the observed state, scenarios and overrides, then the Swarmshift dispatcher and aisle controller.
  - **Hosting (Ravindu, with the accounts in place), 2 to 5 Dec:** switch the deploys on. `POST /api/runs`, `GET /api/jobs/{id}`, `GET /api/options`, the order-volume parameter and the viewer's run form were built on 2 Dec (log schema 1.1.0 adds `header.params`). This work moved up from 7 to 9 Dec, because the hosted run of a changed scenario is now the core of the prototype mark (§5.9).
  - **Baselines (Malindu):** greedy and Hungarian, 2 to 5 Dec. The grid runner and `summary.json`, 5 to 8 Dec.
  - **Viewer (Gihan, with Ravindu and Claude), 2 to 8 Dec:** the full floor, split screen, reason cards, KPI board and director mode.
  - **Fri 4 Dec:** the core mechanism works on the first test scenario. There is no cut check: the team decided on 5 Dec to build everything (§3).
  - **5 to 8 Dec:** ML and Optuna, with the keep-or-drop test (§5.7).
  - **Tue 8 Dec:** all test scenarios run, KPIs measured against FIFO, and the brief's stress scenario chosen (§5.3). Notebook.
  - **9 Dec:** README and run instructions (Lahiru).
  - **Thu 10 Dec:** outside reviewer runs the hosted link and the repo from the instructions alone.
  - **10 to 11 Dec:** record the video (§5.14).
  - **Sat 12 Dec:** the package is complete: report PDF, prototype link with README, and the video file in one Drive folder.
  - **Mon 14 Dec, 11:59 PM:** official deadline.
- **Report sections and owners** (10 Round 2 Technical Report, due Sat 12 Dec):

  | Section | Pages | Owner |
  | --- | --- | --- |
  | 1. Problem and validation | 0.6 | Lahiru |
  | 2. Solution and architecture | 1.0 | Ravindu |
  | 3. Nature lens | 0.5 | Gihan |
  | 4. Prototype and testing | 1.6 | Ravindu and Malindu |
  | 5. Feasibility and impact | 0.7 | Malindu |
  | 6. Disclosures and references | 0.6, with references excluded | Lahiru |

**No cuts (5 Dec).** The overflow placer, cycle counts and loading are all built. Each class of work still sits behind its own scenario section (`vehicles`, `replenish`, `inbound`, `outbound`, `counts`), so the tiny pick-only scenario and its golden log stay as they were.

The implementation plan turns this into tasks with owners.

### 5.14 Demo video

Up to 5 minutes, recorded as a screen recording with voice and uploaded to the Drive folder as a video file. The segments follow 03 Build §9. Scene numbers are the architecture doc's.

| Time | Brief's item | On screen | Scenes |
| --- | --- | --- | --- |
| 0:00–0:30 | The problem | The FIFO peak run: queues and a jammed aisle | 1 |
| 0:30–1:15 | The solution | The threshold rule, the aisle cap, the simulation core and the viewer | — |
| 1:15–2:30 | The prototype running | The dispatcher offers a task with its reason; the aisle cap holds entry to a full aisle | 2, 3 |
| 2:30–3:15 | The prototype running | A changed input from the hosted link (for example 30% more orders or a reach-truck breakdown), run live, then its result | 4 |
| 3:15–4:15 | Test results | Normal and stress scenarios against FIFO on the same seeds, labelled "in simulation", and where Hungarian still wins | 6 |
| 4:15–5:00 | Limitations and deployment | What it cannot do yet, and what a real rollout needs: a WMS export adapter, site data, a shadow pilot and supervisor training | 7, 8 |

Scene 5 is used only if a model shows a measured gain (§5.7). Every member speaks at least once.

## 6. Decisions from the 29 Nov conversation

| # | Decision | Rejected, and why |
| --- | --- | --- |
| 1 | One repo for both ends. Claude builds across both, and tasks get owners from the 21 Nov split. Collaboration is fluid | A separate viewer repo: splits the log contract across two repos |
| 2 | Aisles are single-file lanes of slots, so blocking emerges | Speed falls with crowding by formula: k\* would just read our formula back. Hard aisle capacity: no curve to show |
| 3 | The dispatcher offers the class with the highest P; the seeded stream breaks ties; an explicit reserve pool | Picking a class at random with probability P: leaves people idle while work waits, which raises KPI 1 |
| 4 | Two states, true and observed, and every policy decides from the observed one | Policies see the truth: the robustness claim can't be tested |
| 5 | Flat top-down view | Isometric: cramped in split screen, hides queues, needs drawn art |
| 6 | Keep the step-by-step notebook | Drop it: it's a promise in the submitted proposal |
| 7 | FIFO = a fixed role per person, oldest task first within the role, no added delay | FIFO across all classes: KPI 1 target can't be measured. FIFO with a radio delay: looks rigged |
| 8 | Mixed traffic in aisles for all policies, which is current practice | Strict separation for everyone: not what sites do today |
| 9 | One-way alternating aisles, plus the back-out timeout | Two-way aisles with give-way rules: head-on jams cost days |
| 10 | 20 aisles × 25 bays a side; peak staffing of 24 pickers, 6 reach drivers, 4 forklift drivers; 6 docks | — |
| 11 | One 8-hour shift per run, with two cut-offs | Three shifts with handover: more work, nothing new shown |
| 12 | Swarmshift adds time separation (trucks and pickers never share an aisle) | Shared aisles for Swarmshift too: "safety rules always win" stays words only |
| 13 | Both a CLI run plus "open a log" in the viewer, and a FastAPI what-if | — |
| 14 | Overrides both scripted in scenario files and as "branch from here" through the API | Narrating overrides only |
| 15 | Reviewers need only uv; bun is for development | make plus bun for reviewers: breaks on Windows |
| 16 | Build for three modes: hosted API, local run, logs only. The risk of the hosted API sleeping is accepted | Local API only |
| 17 | Under missing scans, the driver's check (true state) stops a truck at the entry; unseen pickers are logged | The truck enters on observed data and a violation is counted: the claim becomes "rarely share" |
| 18 | If loading is cut, KPI 3 = staged at the dock 20 minutes or more before departure. Superseded on 5 Dec: nothing is cut, so KPI 3 counts orders loaded before their truck leaves | — |
| 19 | Apache-2.0, a NOTICE file and "Copyright 2026 the Swarmshift authors". No AUTHORS file | MIT: no NOTICE requirement, says nothing on names or patents. AGPL-3.0: can put off pilot partners |
| 20 | Ravindu manages the GitHub repo (creation, visibility, collaborators) | — |
| 21 | CI/CD on GitHub Actions. The viewer deploys to Cloudflare Pages and the API to a Hugging Face Space, from the thin slice onward (13 Dec: the API moved to Render, §5.9). Cloudflare instead of Vercel is my call | Vercel: its free plan is for non-commercial use only |
| — | bun for the web toolchain; Python on uv | pnpm |
| — | Build approach B (thin path first) | A and C (§4) |

**Decisions of 2 Dec, after the Round 2 brief** (recorded in 03 Build and the 00 Start Here decision log)

| # | Decision | Why |
| --- | --- | --- |
| 22 | The hosted link runs the real simulation on a reviewer's input, through a small hosted Python API behind the viewer. Saved runs are the fallback | The brief marks a working core mechanism "accessible by link" at 30 of 100, and a replay alone could read as a recording |
| 23 | Keep a learning model only where a test shows what it adds. Scene 5 is dropped unless a model shows a measured gain | "AI components added for their own sake" are not rewarded |
| 24 | The video is a screen recording. 60 fps capture and motion effects are optional | Production quality is not scored |
| 25 | The video segments cover the brief's five items, including a stress case | The brief lists the five items |
| 26 | Keep the full sweep of scenarios and policies, but lead the report and the video with two scenarios against FIFO | The brief asks for two scenarios with input, baseline, result and metric |

## 7. Left to the builder

These are the author's calls, marked **(my call)** above, and can be changed:
- the repository layout
- the speed and time defaults
- slotting by velocity class
- break times
- the 5% wrong-location rate
- the base for the fault scenarios
- volume calibration
- Hungarian re-solving on free events
- trucks taking two slots
- the Optuna objective and budget
- the replay-log window fallback
- the size and speed targets
- how `demo` gets the built viewer
- the API host (Render since 13 Dec)

Added after the reviewer's read:
- the scan-error rates and record-correction rules (§5.3)
- the demo-only `faults` scenario
- the CSV import format
- the 40-aisle layout
- skipping pick lists whose first aisle is at its cap
- the overtime definition
- the two ablation variants
- flagging a scan when either the rule or the model fires
- the scope of the determinism guarantee
- the size of the sensitivity check

Added on 2 Dec: the bounds of the order-volume parameter (§5.9).

Added on 3 Dec, in the policies plan (§5.5): asking every free person again, policy parameters with untuned defaults and `--param` overrides, Hungarian without a debounce, offering a capped list when every list is capped, and re-sequencing at set-off.

Added on 5 Dec, in the full-floor plan: where the docks, staging, parking, reserve and overflow sit (§5.2); vehicles as agents reserved at assignment; stock levels and replenishment sources; the inbound schedule and free reserve on `peak`; outbound pallets and their close rule; one location per count task and the sweep window; who holds which licence on `peak`; back-out only for pick lists; the gate priority; the urgency formula and c; and Hungarian's lateness for unassigned tasks. The team also decided on 5 Dec to make no cuts (§3).

Added on 5 Dec, in the data-quality plan: the five scan kinds and what the observed state learns from each (§5.4); wrong records as swapped pairs, routed when a list becomes visible; a count fixing both records of a pair; duplicating only SKU scans; how a breakdown goes down and is reported; break groups by id; absences drawn per seed; overrides firing first at their moment, open-floor send targets and the rejection reasons; and the `--set` keys and run ids (§5.9).

Added on 5 Dec, in the demand and scenarios plan: scenario inheritance and what the params hash reads; the demand profile's filters and bins, lines per order limited to a trolley, and arrivals stretched over the shift (§5.3); slotting weights by velocity rank (§5.2); the CSV import's rules and samples; how calibration measures busy time; reading the CBSL months from the chart; the reserve pool's members and total stimulus; heavy work, SKU weights and the fairness cap; the overflow placer's load, larder slot and single risk term, and tuning that term; one-pass same-lane replenishment and split pallets feeding one replenishment each; and the driver clearing stale records (§5.5). The team decided peak's order volume (§5.3).

Added on 6 Dec, in the grid plan: the grid's six scenarios and its flags; scaling task times and staffing (§5.9); how each reported figure is measured, including blocked share on foot and overtime on pick work (§5.6); what `summary.json` holds and how policies are compared with FIFO; the demo's summary; and running the grid in the deploy job.

Added on 6 Dec, in the viewer plan: binary search in place of keyframes; the occupancy colour counting the truth; which tasks show as markers and how long trucks stand at docks; opening `peak-fifo-0` by default; the override's minute, which runs can be branched, and the API dropping repeated scenario overrides; each scene's run and moment; and the demo-only runs in the deploy (§5.10).

Added on 6 Dec, in the ML plan: how runs switch models and name them; the forecaster's classes, features and baseline, and d's default; the task-time model's target and features; the detector's features, the stock book, scoring against the record at scan time, when a flag hints and counts, and the reserve pool counting flagged faces first; the tuner's sampler, ranges, seeds and check; one ablation variant per model; the keep rule's pooling and its 8 of 10 seeds; where flow density is measured; and the viewer's forecast strip, anomaly panel, models and flow cards, and scenes 4 and 5 (§5.5 to §5.10).

Added on 6 Dec, in the results plan: the stress scenario; the brief's four fields and the table of what each model adds, in the report; the committed summaries and the README's generated Results section; and how the notebook is built (§5.3, §5.6, §5.11).

Added on 11 Dec, in the targets plan: `swarmshift refresh` (§5.6); detours at a held gate, and k\* 2 with no hold as the defaults; live lists and the displaced SKU's hint (§5.5); wrong-location picks in the tuning objective (§5.7).

Also left to the builder: the exact pydantic field names, the internal structure of the SimPy processes, the viewer's component structure, and the visual details within the Figure 3 palette.

## 8. Open items outside the build

- **Settled by the Round 2 brief:** the video is up to 5 minutes, a screen recording with voice, uploaded as a file. The deadline is Mon 14 Dec, 11:59 PM. Judges get a report, a prototype link with a README, and the video, all in one Drive folder.
- **Still open with the organisers** (tracked in 00 Start Here):
  - whether hosted saved runs plus new runs with changed inputs meet "accessible by link";
  - whether the prototype link may point to a public GitHub repository, since the brief names Drive or a private repository for code;
  - whether the 5-page limit includes the cover, the diagram and the disclosures;
  - file names (until told otherwise, the report is `NEXUS_IDEATHON_HOTFIXERS_R2.pdf`).
- **Hosting the API (settled 13 Dec):** Hugging Face needs PRO for Docker Spaces, so the API moved to Render's free plan (§5.9).
- **The hosted API may be asleep** when an evaluator clicks. Render's free services sleep after 15 minutes without a request and take about a minute to wake. A scheduled workflow (`keepalive.yml`) visits every 10 minutes once `API_BASE` is set, which keeps one service up within Render's 750 free hours a month; GitHub may run it late. The viewer also shows "waking the run server" and keeps asking.
- **No blocked-aisle exception yet.** The brief's examples include "a blocked aisle", and the aisle controller is the mechanism that would handle it. One option: an override that closes an aisle for a time window, which every policy must route around. It is not built, and adding it is the team's call.
- **The interview isn't logged.** The proposal cites "confirmed by interview, 24 Nov", but the 07 Tracker Interviews tab has no I-01 row. Scene 1 and report section 1 need the quote.
- **The LKR wage figure** for the overtime impact number. It comes from 04 Pitch or the team, and is labelled as an assumption either way.
- **Volume calibration (done 5 Dec):** at the size probe's 1,600 lines/hour, FIFO finished only 1,406 of 4,308 tasks in 8 hours. Calibration (§5.3) now sets `normal` at 334 and `peak` at 912 lines an hour. The team chose peak's 90% floor over the CBSL ratio, so the report calls peak a stress setting.
- **Long invoices:** 37.4% of UCI invoices have more than 20 products and are left out of the order shape (§5.3). Splitting them across several pick lists would keep them. The team decides whether that is worth doing.
- **A team ownership agreement:** a short written note that the four authors own Swarmshift jointly and must all agree before it is relicensed or entered in another competition. Future competitions' own rules (such as "created specifically for" clauses) decide eligibility, not the licence.

## 9. Sources

- NEXUS 2026 organisers (Rotaract Club of the University of Moratuwa), *Round 2 Brief: DEVELOP: Build & Validate Your Solution*, received 2 Dec 2026 (PDF in the team Drive folder)
- Gue, Meller & Skufca (2006), narrow-aisle picker blocking: https://lin-web.clarkson.edu/~jskufca/aislesk.pdf
- Poissonnier et al. (2019), ant traffic under crowding: https://elifesciences.org/articles/48945
- Chen, D. (2012), *Online Retail II*, UCI Machine Learning Repository, CC BY 4.0: https://archive.ics.uci.edu/dataset/502/online+retail+ii
- Central Bank of Sri Lanka, *Monthly Economic Indicators*, September 2026, table 13 (Port Services; data from the Sri Lanka Ports Authority): https://www.cbsl.gov.lk/sites/default/files/cbslweb_documents/statistics/mei/MEI_202609_e.pdf
- Aisle-sharing practice and guidance: Britsafe, https://www.britsafe.org/safety-management/2025/keeping-people-safe-around-material-handling-equipment-at-peak-times; Cisco-Eagle, https://www.cisco-eagle.com/blog/2012/06/22/protecting-order-pickers-in-rack-aisles/; Safe Work Australia, https://www.safeworkaustralia.gov.au/sites/default/files/2021-04/Traffic%20management%20guide%20for%20warehousing.PDF
- SciPy `linear_sum_assignment`: https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html
