# Swarmshift Round 2 prototype: design

**Date:** 29 Nov 2026 · **Status:** draft for approval · **Owner:** Ravindu (AI & tech lead)

**Inputs:** the architecture doc ([Swarmshift prototype: architecture, stack and demo plan](https://claude.ai/artifact/TLsEfLzr1oBfZjumNYcsCm)), the Round 1 proposal as submitted on 24 Nov (binding for what the prototype promises), 03 Build (partly out of date: it says "no trained model" and lists Streamlit), 01 Scenario, and the design conversation of 29 Nov.

Where this doc says **(my call)**, the design conversation did not settle it. The author chose it and the team can change it. Everything else was decided in the conversation.

---

## 1. Intent

Round 2 of the NEXUS '26 Ideathon runs 30 Nov to 14 Dec. The team's internal deadline is Sat 12 Dec. The handbook asks for three things:

1. An explanation of how AI is used and why it fits.
2. A basic prototype that shows the key idea and its main workflow.
3. A brief video on limitations, privacy, feasibility and responsible AI.

The Round 1 problem statement adds that reviewers must be able to **run, test and inspect** the prototype. Judges score idea quality, validation, practical feasibility, effective use of AI, scalability and potential impact. The top 6 teams go to the 20 Dec finale.

The prototype is a **replayable warehouse simulation with an animated floor view**. The video is judged on what it shows, and a moving floor shows the colony rules working within seconds. The Python core does all the deciding and writes event logs. The browser viewer only plays them back.

**Success looks like:**
- the eight video scenes in the architecture doc can be recorded from fixed links;
- a hosted link that judges can open;
- a one-command local run;
- an honest KPI table across 240 seeded runs, including the places where Hungarian assignment wins.

## 2. Goals, non-goals, anti-goals

**Goals**
- Simulate the scenario warehouse so that aisle blocking *emerges* from the model. It must not come from a formula we wrote.
- Run four policies (FIFO, greedy, Hungarian, Swarmshift) on identical seeds and identical floor physics. The one deliberate difference is Swarmshift's time separation (§5.5).
- Measure the four proposal KPIs and report the mean and spread over 10 test seeds for each of the 6 scenarios.
- Include the four ML models and the Optuna tuning promised in proposal §5.2. The rules must still work when every model is switched off.
- Build a viewer with replay, split screen, reason cards, director mode and a KPI board. It runs in three modes (§5.9).
- Give reviewers several ways in: the hosted link, `uv run swarmshift demo`, a CLI run of their own scenario, opening a log file, what-if runs through the API (hosted or local), and branching a run with an override.
- Provide a notebook that walks through the rules step by step (promised in proposal §6).
- Cover the architecture doc's eight scenes and its guideline table. Where this doc says nothing, the architecture doc and the submitted proposal still bind.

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
- **Claims beyond the simulation.** Every number is labelled "in simulation, synthetic data".
- **Ranking or scoring individual workers,** or storing any personal data.
- **Decisions computed in the viewer.** The viewer only replays and requests runs.
- **A language model in the decision loop.**
- **Hiding where Hungarian wins.**
- **Moving blocking somewhere else and calling it a reduction.** Gate holds count as blocked time (§5.6).

## 3. Constraints

- **Time.** Build from 30 Nov to 12 Dec. Cut check on Fri 4 Dec, with this cut order: overflow placer first, then cycle counts and loading. The dispatcher and the aisle cap are never cut.
- **Team.** Four people working fluidly across folders. The 21 Nov split is the default: Ravindu on simulation, rules and ML; Gihan on the viewer and director mode; Malindu on baselines, the run grid and the KPI board (with Gihan); Lahiru on the README, run instructions and the outside-reviewer test on Thu 10 Dec.
- **Reviewers may use Windows.** The reviewer path needs only uv: no make, no bun.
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
- **Other areas**
  - A bulk reserve zone of pallet racking sits near the docks. Only reach trucks work there.
  - 6 dock doors, with staging lanes next to them.
  - A depot where pick lists start and finished picks are dropped at staging.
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
  - T is tuned by Optuna. Back-out is part of the aisle controller, so only Swarmshift uses it (§5.5).
- **Mixed traffic.** Pickers and trucks share aisles, which is current practice at many sites. Only Swarmshift adds time separation.
- **Speeds and times.** Every value is an assumption in `assumptions.yaml`. Task times and staffing are also varied by ±20% in a published sensitivity check (§5.12). Starting values **(my call)**:
  - picker walking with a trolley: 1.0 m/s
  - pick time per line: lognormal, mean 12 s
  - reach truck: 2.0 m/s in the open, 1.0 m/s inside an aisle; 40 s to lift or lower a pallet
  - forklift: 2.5 m/s; 60 s to load each pallet
  - cycle count: 90 s per location
  - wrong-location search penalty: 180 s, times 1.5 for temporary staff
  - bay width: 2.7 m
- **A second, larger layout,** `data/layouts/large-40-aisle.yaml` (40 aisles, 8,000 SKUs), must load, run and render. It appears in scene 8 to show scalability, and no KPI claims rest on it **(my call)**.

### 5.3 People, vehicles, work and scenarios

**People**
- Each person is an agent with a synthetic ID (W01 and up), a set of licences (pick, count, reach, forklift), a role for the FIFO baseline, and a group (permanent or temporary).
- Temporary staff hold only the pick licence. They pick 15% slower and pay the larger search penalty.

**Peak staffing (assumption)**
- 24 pickers, 6 of them temporary.
- 6 reach-truck drivers, 2 of whom also hold a pick licence.
- 4 forklift drivers, 1 of whom also holds a reach licence.
- 2 permanent pickers also hold the count licence.

A normal day has 18 pickers and the same drivers.

**Vehicles**
- A pool of 6 reach trucks and 4 forklifts, parked near the docks.
- A licensed person collects a free vehicle when a task needs one.

**Breaks**
- One 30-minute break per person, staggered in three groups starting at 10:15, 10:45 and 11:15 **(my call)**.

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
- **Volume calibration (my call):** set normal-day volume so that FIFO pickers are about 75% busy. Peak volume is normal volume times the ratio of the peak month to the mean month in CBSL port volumes. If that leaves FIFO pickers less than 90% busy on the peak day, tell the team instead of quietly raising the volume.
- **CSV import (scene 8).** `swarmshift run --orders export.csv` replaces the generated orders with a CSV of order lines (`order_id, sku, qty, created_at`). An optional `--locations` file supplies a location master (`sku, aisle, bay, side, level`). This is the shape of an adapter for a real WMS export, and a sample file ships with the repo **(my call)**.

**Cut-offs (assumption)**
- Trucks depart at 10:00 and 13:30.
- Orders received before 08:30 go on the 10:00 truck. Orders received before 12:00 go on the 13:30 truck. Later orders are not counted.
- An order meets its cut-off when every line is picked, staged and loaded before its truck departs.

**Inbound**
- Inbound trucks arrive on a fixed schedule (assumption).
- Their pallets are unloaded, staged and then put away.

**Scan and location errors (my call)**
- At shift start, 5% of SKUs have a recorded face that differs from their true face.
- A picker sent to a recorded face where the SKU is missing pays the search penalty. They then find the SKU at its true face and scan it there. This happens under every policy, and every policy can see that scan.
- Two more error types are injected, so the anomaly detector has more than one kind to find:
  - duplicate scans, on 1% of scans
  - count mismatches, where a count scan disagrees with stock after recent picks, on 2% of count scans

  Every injected error is labelled in the log as ground truth.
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

**Overrides**
- A scenario file can list overrides, for example `{t: "10:42", type: reassign, task: <id>, worker: W07}` or `{t: ..., type: send_vehicle, vehicle: RT3, to: dock-2}`.
- The simulation applies them and logs them, and the policy carries on from the changed state.
- Task IDs are deterministic because each source of randomness has its own stream.
- An override that becomes invalid is logged as rejected. For example, the task may already be done.

### 5.4 True state and observed state

The simulation keeps two states:
- The **true state**: where everything really is.
- The **observed state**: what the system can know. It is built only from WMS exports and scan events.

Every policy decides from the observed state only. A test enforces this: policy modules cannot import the true state.

Observed-state rules (all rates and delays are assumptions):
- **New tasks.** They become visible only at the next WMS export tick, every 5 minutes.
- **A person becoming free.** Each finishing task sends a "free" scan. If that scan is missing (scans20), the system learns the person is free only from their next scan, or after a 3-minute "radio in" fallback.
- **Positions.** The system knows the location of each person's last scan.
- **Aisle occupancy.** Taken from zone check-in scans, so a missing scan means someone isn't counted.
- **Task completion.** Taken from confirm scans. If the confirm scan is missing, the task looks in progress until the next export reconciles it.
- **Breakdowns.** The system learns about them when the driver reports, 2 minutes later.

On the normal day the two states are almost identical.

### 5.5 Policies

**Shared interface**
- A policy decides one free person's next task from an `ObservedState` snapshot, or tells them to wait.
- Policies that have an aisle controller also decide admission at an aisle entry: admit, re-sequence the list, or hold.
- Every policy uses the same task-time estimator: the ML task-time model, or standard times when models are switched off.

**FIFO (today's manual practice)**
- Each person keeps one fixed role for the whole shift, as on the supervisor's static list.
- A free person takes the oldest observed task in their role's classes.
- Pick lists follow S-shape order. Aisles are shared, there is no cap, and there are no location hints.

**Greedy**
- A free person takes the nearest observed task (by travel time from their last observed position) in any class they're licensed for.
- Otherwise the same as FIFO.

**Hungarian**
- Whenever someone becomes free (debounced to 10 s), it re-solves `scipy.optimize.linear_sum_assignment`. The matrix is every free person against every observed waiting task they're licensed for.
- Cost = estimated travel time + estimated task time + w_late × estimated minutes late.
- Otherwise the same as FIFO.
- It re-solves on every free event, not on a fixed timer, which gives it its best showing **(my call)**.

**Swarmshift**
- **Dispatcher**
  - Stimulus for task class j: s_j = a·(queue length) + b·(oldest age) + c·(deadline urgency) + d·(forecast arrivals in the next 30 minutes). The forecast term is 0 when the forecaster is off.
  - Threshold θ_ij for person i and class j:
    - It starts from licences and primary skill.
    - It falls by ξ after person i does a task of class j, rises by φ when they don't, and stays within bounds.
    - It resets each run.
  - P_ij = s_j² / (s_j² + θ_ij²). The dispatcher offers the licensed class with the highest P that has observed waiting work. The seeded random stream breaks ties.
  - Within that class it picks the oldest task. A travel weight λ is available, defaulting to 0 and tuned by Optuna.
  - For pick work, it skips pick lists whose first aisle is at its cap. A free picker then takes another list instead of joining the queue, which is what scene 3 shows **(my call)**.
  - **Reserve pool:** R multi-licensed people do cycle counts while total stimulus is below a peak level Ŝ. They are released to urgent work above Ŝ and go back below 0.8·Ŝ.
  - **Fairness:** at most 3 heavy tasks in a row, with breaks respected. "Heavy" means pallet tasks, plus pick lists over a weight threshold, where weight classes are assigned synthetically to SKUs.
  - **Reason line,** logged with the full score vector. Example: `Replenishment · 12 waiting · oldest 18 min · P 0.81 (next: Pick 0.64)`.
- **Aisle controller**
  - A soft cap k\* on the observed occupancy of each aisle, with hysteresis: the gate closes at k\* and reopens at k\*−1.
  - When a picker's next aisle is at the cap, its list is re-sequenced so that aisle comes later. If no other aisle remains, the picker is held at the entry for up to T_hold and then admitted.
  - **Time separation:** a truck enters an aisle only when it has no observed pickers. The gate holds new pickers while a truck waits or works there.
  - **Driver's check:** at the entry, the driver looks down the aisle before going in, as drivers do today. This check uses the true state. If the observed state said the aisle was empty but a picker is inside, the truck waits and a `safety_check` event records an unseen picker. Trucks and pickers therefore never share an aisle under Swarmshift, and the log counts how often the data alone would have got it wrong.
  - Back-out after T (§5.2).
- **Overflow placer (cut first if behind)**
  - Applies when an inbound pallet has no bulk slot.
  - It chooses between larder (one slot near the SKU's forward zone) and scatter (split across zones). The score is the travel saved, minus a congestion cost, minus stock-out risk.
  - Candidate slots are scored by forecast zone demand and crowding.
  - The baselines put overflow in the nearest free slot to the dock.
- **Location hint.** For SKUs the anomaly detector has flagged, the pick goes to the last-scanned location instead of the recorded face. The baselines always use the recorded face.

### 5.6 KPIs

All four KPIs are measured on the true state.

1. **Idle-while-queued minutes**
   - Counts time a person is free and at least one task they're licensed for is waiting unassigned. Time on a break doesn't count. Time in the reserve pool doing counts doesn't count either, because that is work.
   - Counts time a vehicle sits parked while a task needing it waits.
   - People and vehicles are reported separately and as a total.
   - Under FIFO this captures "free, while work they're licensed for waits outside their role". That is the interview finding and the honeybee point.
2. **Aisle-blocked minutes per shift.** Time movers want to move along their route but can't. It includes:
   - waiting behind an occupied slot
   - waiting at an aisle entry
   - waiting for a truck to clear
   - **gate holds**

   Re-sequencing is not blocked time. Gate holds are included so Swarmshift can't shift blocking into holds and call it a reduction.
3. **Share of orders meeting the dispatch cut-off:** orders loaded before their truck departs, divided by orders due that shift.
4. **Picks that start at a wrong recorded location:** pick visits to a face where the SKU isn't. The baseline is peak FIFO with wrong locations and no flags.

**Also reported:**
- lines per hour
- travel distance
- task counts and heavy-task share by worker group (the fairness check in 03 Build)
- unseen-picker catches: how often Swarmshift's driver check stopped a truck that the observed state would have let in. Shown in scene 7 as a limit of the data.
- the forecaster's error (MAE) against a moving average
- the anomaly detector's precision and recall against the injected ground truth, and against a fixed-rule filter
- **overtime hours:** the person-hours needed after 14:00 to clear the work due that shift, at the policy's own end-of-shift rate, priced at a labelled LKR wage assumption. This is the impact figure for scene 6 **(my call)**.

**Ablations (my call).** Two extra Swarmshift variants run across all six scenarios on the test seeds:
- **untuned defaults:** the "default beside tuned" comparison in scene 5
- **rules only, every model off:** shows what the ML adds

That is 120 more runs, reported beside the main grid.

**How results are reported:**
- mean, standard deviation and min to max over test seeds 0 to 9, for each scenario and policy
- the targets, judged against FIFO on the peak day: −20%, −30%, +5 percentage points, −50%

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
- **Optuna tuner.** Tunes θ base, ξ, φ, a, b, c, d, λ, k\*, T, T_hold, R and Ŝ.

**Data split**
- Training and tuning use seeds 100 to 149. Test seeds 0 to 9 are never used for either.
- The forecaster and the task-time model train on FIFO runs from the training seeds, across all six scenarios.

**Optuna objective**
- The mean over the six scenarios of (idle ÷ FIFO idle) + (blocked ÷ FIFO blocked) − (cut-off share − FIFO cut-off share) ÷ 5 percentage points **(my call)**.
- Budget of about 200 trials **(my call)**.

**Measured k\*.** Throughput against occupancy is measured for each aisle in FIFO runs. That measured flow-density curve is plotted in the notebook and in scene 3, next to the k\* that Optuna picked.

**Packaging**
- Model files go in `models/`. `swarmshift train` and `swarmshift tune` rebuild them reproducibly.
- With every model switched off, the forecast term is 0, standard times are used, and there are no flags.

### 5.8 Event log: the contract between the simulation and the viewer

**Format**
- One gzipped JSON file per run.
- It is self-contained, so the viewer never needs another file.

**Header**
- schema version, run spec (scenario, policy, seed) and `params_hash` (policy, seed and the exact scenario, layout and assumptions file contents)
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
| `flag` | scan, score, rule or model |
| `gate` | aisle, state: `open` / `closed` / `truck` / `backout` |
| `safety_check` | aisle, truck, pickers the observed state missed (Swarmshift's driver check) |
| `override` | spec, applied or rejected |
| `vehicle` | id, state: `up` / `down` / `reported_down` |
| `truck_depart` | dock, cut-off, orders on time, orders late |
| `forecast` | every 5 minutes: predicted and actual arrivals per class |
| `kpi` | every 60 s: running totals of all KPIs |

**One source of truth**
- The log is defined once, as pydantic v2 models in `swarmshift.log`.
- `swarmshift log schema` exports JSON Schema. `bun run gen:types` in `web/` turns it into TypeScript types with json-schema-to-typescript.
- CI fails if the generated types are out of date.

**Versioning**
- Semver. v0 during the thin path. **v1.0.0 frozen on 30 Nov 2026.**
- Changes after that are additive (minor versions) unless the team agrees otherwise.
- **Rule for 1.x additions:** a new field is nullable with a default of `None`, and the viewer treats a missing or null value the same way (`== null`). A 1.0.0 log has no such field, but the generated TypeScript marks defaulted fields as required. Planned additions: `pick.face`, `pick.wrong_location`, header parameters and overrides.

**Size budget**
- About 5 MB gzipped per full-shift replay log.
- **Measured 30 Nov 2026** (`data/scenarios/size-probe.yaml`: the 20-aisle floor, 24 pickers, 8-hour pick-only shift, FIFO): **336 KB gzipped** (3.4 MB raw, 22,857 events), and **6.5 s** wall time on a laptop including uv start-up. Both are well inside budget, so replay logs cover the whole shift, with no time window.

**Determinism**
- Each source of randomness gets its own stream from `numpy.random.SeedSequence.spawn`: arrivals, task times, scan drops, absences, tie-breaks and wrong-location sampling.
- An override at time t therefore leaves everything before t identical, which is what branching depends on.
- Tests check both byte-identical reruns and an identical log prefix up to the override time.
- **Scope of the guarantee (my call).** Byte-identical means on the same machine with the same lockfile. Across machines, the tiny golden logs must match on Linux and on Windows in CI. That catches drift between platforms without promising it for every run.
- **How it's kept:**
  - times are written to the log rounded to milliseconds
  - LightGBM inference runs single-threaded with `deterministic=True`
  - the Python hash seed is fixed
  - no decision iterates over an unordered set
- **Branching never mixes machines.** The server that computes a branch also computes its base run (or has it cached), and the viewer switches to that pair.

### 5.9 Run modes, CLI, API and hosting

**CLI**
- `swarmshift run --scenario peak --policy swarmshift --seed 3 [--set staff_absent=0.2 ...] [--overrides file.yaml] -o out.json.gz`
- `swarmshift grid`
  - Runs all 6 × 4 × 10 = 240 runs in parallel processes and writes `summary.json`.
  - Writes full replay logs only for seed 0 of each scenario and policy pair (24 logs).
- `swarmshift data fetch`, `swarmshift train`, `swarmshift tune`, `swarmshift log schema`
- `swarmshift serve` starts FastAPI, serving the built viewer and the API.
- `swarmshift demo` is the reviewer path:
  1. If there are no precomputed runs, it runs a small subset: peak and scans20, all four policies, seed 0.
  2. It serves the viewer and the API.
  3. It opens the browser.

  It uses `web/dist` if present. Otherwise it downloads the built viewer from the latest GitHub release **(my call)**.

**API (FastAPI)**

| Route | What it does |
| --- | --- |
| `GET /api/health` | health check |
| `GET /api/runs` | list precomputed and cached runs |
| `GET /api/runs/{id}` | return a log |
| `POST /api/runs` | submit a run spec, get a job id |
| `GET /api/jobs/{id}` | job status, then the run id |

- One run at a time, from a queue. Results are cached by parameter hash.
- Parameters are bounded: seeds 0 to 999, absence 0 to 50%, missing scans 0 to 50%, one shift, at most 20 overrides.
- CORS allows the hosted viewer's address.
- **Branching** is a normal `POST /api/runs`: the original spec plus one more override at time t. If the base run isn't cached, the API computes it too, and it returns both ids.

**Three viewer modes,** detected when the viewer loads:
1. **Logs only:** the hosted precomputed runs, or a file the user opens or drags in.
2. **Local API,** through `swarmshift demo` or `serve`.
3. **Hosted API.** If it doesn't answer, the viewer shows "waking the server", keeps playing precomputed runs, and hides the what-if and override controls until the API responds.

**Hosting and deployment (GitHub Actions)**
- **Viewer:** a static build on Cloudflare Pages, with the replay logs, a `runs/index.json` and `summary.json` as static files.
  - Cloudflare instead of Vercel **(my call)**: its free plan has no non-commercial limit, which matters if the proposal's pilot goes ahead.
  - Pull requests from the repo get preview deployments.
- **API:** a Docker Space on Hugging Face, on free CPU **(my call; check the free-tier sleep and CPU rules before relying on it)**.
  - A deploy script puts together the Space bundle (Dockerfile, Space README, `src/`, `data/`, lockfile) and uploads it.
  - Its CORS allows the Pages address.
- **When deploys run:** pushes to `main` deploy both, after CI passes.
- **Releases:** the built viewer is also attached to each GitHub release (tag `v*`), so `demo` can download it. This comes in a later plan.
- The team accepted the risk that the hosted API is asleep when a judge clicks.

**Speed target.** One full peak shift runs in under 20 s on a laptop, so branching feels like a short wait **(my call)**.

### 5.10 Viewer

**Stack:** React, TypeScript, Vite and PixiJS v8 for the floor; Tailwind and shadcn/ui for the panels; visx for charts; Framer Motion for callouts. All built with bun.

**Look:** a flat top-down view in the Figure 3 and proposal palette. A slight isometric tilt is a stretch goal only.

**Core**
- **Log loader:** fetch, file picker or drag-and-drop, gunzipped with `DecompressionStream`.
- **Clock:** play, pause, speeds from 1× to 120×, and scrubbing. A keyframe of the full state every 60 s of simulated time makes seeking fast.

**Floor layers**
- aisles coloured by occupancy relative to k\*
- gates: green when open, red when closed, amber while a truck holds the aisle
- pickers as dots, trucks as rectangles
- task markers, docks and departing trucks

**Panels**
- **Reason card** for a clicked worker, with their threshold curves. Drawn from the logged score vector, never recomputed.
- KPI strip
- forecast strip (scene 5)
- anomaly panel with location hints (scene 4)
- override cards (scene 7)
- **KPI board** across all 240 runs, from `summary.json` (scene 6)

**Split screen.** Two logs with the same seed, on one shared clock (scene 2).

**Director mode.** `?scene=N` runs a scripted camera, speed, run selection and callouts from `web/src/director/scenes.ts`, so every take is identical.

**What-if and override,** shown only when an API answers:
- a run form for scenario, policy, seed and bounded parameters
- **branching:** pause, drag a task onto a worker (or a vehicle onto a dock), and the viewer posts the branch request, then seeks to t in the new log

### 5.11 Notebook

`notebooks/rules_step_by_step.ipynb` covers:
- one dispatch decision: stimuli, thresholds, and the P curve with the chosen point
- one aisle-cap decision: occupancy, k\* and the re-sequenced list
- the measured flow-density curve against the tuned k\*
- the KPI table from `summary.json`

It runs from committed artifacts only and takes less than a minute.

### 5.12 Testing

**Tests first for the rules,** each on tiny hand-built floors where the right answer is obvious:
- lane blocking
- back-out
- trucks blocking a lane, and time separation
- gate hysteresis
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

**CI (GitHub Actions):** ruff, pytest on Linux and Windows, a typecheck, `bun test`, the check that the generated TypeScript types are current, and the Playwright smoke test. Deployment (CD) is covered in §5.9.

### 5.13 Build order

- **Mon 30 Nov to Tue 1 Dec: the thin path.**
  - Tiny layout (2 aisles), 3 pickers, FIFO.
  - A real SimPy run writes log v0, the viewer plays it, and `swarmshift demo` serves it.
  - Freeze log v1 on Tue evening, and check the replay-log size against the budget.
- **From Wed 2 Dec, in parallel:**
  - **Simulation (Ravindu), 2 to 5 Dec:** full layout and lanes, vehicles, all task classes, the observed state, scenarios and overrides, then the Swarmshift dispatcher and aisle controller.
  - **Baselines (Malindu):** greedy and Hungarian, 2 to 5 Dec. The grid runner and `summary.json`, 5 to 8 Dec.
  - **Viewer (Gihan, with Ravindu and Claude), 2 to 8 Dec:** the full floor, split screen, reason cards, KPI board and director mode.
  - **Fri 4 Dec:** cut check, applying the cut order in §3.
  - **5 to 8 Dec:** ML and Optuna.
  - **7 to 9 Dec:** API, hosting and the what-if UI.
  - **8 Dec:** notebook.
  - **9 Dec:** README and run instructions (Lahiru). **10 Dec:** outside reviewer. **10 to 11 Dec:** record. **12 Dec:** final.

**Making cuts clean (my call).** The overflow placer, cycle counts and loading each sit behind a scenario flag, so a cut is a configuration change, not a rewrite. What each cut means:
- **Overflow placer:** every policy uses the nearest free slot, and scene 4 drops the overflow element.
- **Cycle counts:** the reserve pool and flag-triggered counts go. Flags still drive the location hint, and records are never corrected mid-shift under any policy.
- **Loading:** an order counts as on time when it is staged at its dock at least 20 minutes before its truck departs. The 20 minutes is a fixed loading allowance, labelled as an assumption. Every policy gets the same rule, the README says so, and the definition is fixed before any numbers are published.

The implementation plan turns this into tasks with owners.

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
| 18 | If loading is cut, KPI 3 = staged at the dock 20 minutes or more before departure | — |
| 19 | Apache-2.0, a NOTICE file and "Copyright 2026 the Swarmshift authors". No AUTHORS file | MIT: no NOTICE requirement, says nothing on names or patents. AGPL-3.0: can put off pilot partners |
| 20 | Ravindu manages the GitHub repo (creation, visibility, collaborators) | — |
| 21 | CI/CD on GitHub Actions. The viewer deploys to Cloudflare Pages and the API to a Hugging Face Space, from the thin slice onward. Cloudflare instead of Vercel is my call | Vercel: its free plan is for non-commercial use only |
| — | bun for the web toolchain; Python on uv | pnpm |
| — | Build approach B (thin path first) | A and C (§4) |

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
- Hugging Face as the API host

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
- the flags that make cuts clean

Also left to the builder: the exact pydantic field names, the internal structure of the SimPy processes, the viewer's component structure, and the visual details within the Figure 3 palette.

## 8. Open items outside the build

- **Questions for the organisers:** video length limit and format, the exact Round 2 deadline, and whether judges want a link, a repo or the video alone. Until they answer, plan for a video of 5 minutes or less plus a public link.
- **The interview isn't logged.** The proposal cites "confirmed by interview, 24 Nov", but the 07 Tracker Interviews tab has no I-01 row. Scene 1 needs the quote.
- **The LKR wage figure** for the overtime impact number. It comes from 04 Pitch or the team, and is labelled as an assumption either way.
- **Volume calibration needed before KPI runs:** at the size probe's 1,600 lines/hour, FIFO finished only 1,406 of 4,308 tasks in 8 hours, so the floor is badly overloaded. The full-simulation plan must calibrate order volume as §5.3 describes (normal day about 75% busy) before any KPI numbers mean anything.
- **A team ownership agreement:** a short written note that the four authors own Swarmshift jointly and must all agree before it is relicensed or entered in another competition. Future competitions' own rules (such as "created specifically for" clauses) decide eligibility, not the licence.
- **Hugging Face free-tier rules** for sleeping and CPU need checking before the API is hosted there.

## 9. Sources

- Gue, Meller & Skufca (2006), narrow-aisle picker blocking: https://lin-web.clarkson.edu/~jskufca/aislesk.pdf
- Poissonnier et al. (2019), ant traffic under crowding: https://elifesciences.org/articles/48945
- UCI Online Retail II: https://archive.ics.uci.edu/dataset/502/online+retail+ii
- CBSL Monthly Economic Indicators: https://www.cbsl.gov.lk/sites/default/files/cbslweb_documents/statistics/mei/MEI_202609_e.pdf
- Aisle-sharing practice and guidance: Britsafe, https://www.britsafe.org/safety-management/2025/keeping-people-safe-around-material-handling-equipment-at-peak-times; Cisco-Eagle, https://www.cisco-eagle.com/blog/2012/06/22/protecting-order-pickers-in-rack-aisles/; Safe Work Australia, https://www.safeworkaustralia.gov.au/sites/default/files/2021-04/Traffic%20management%20guide%20for%20warehousing.PDF
- SciPy `linear_sum_assignment`: https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.linear_sum_assignment.html
