# Demand, Scenarios and Swarmshift's Remaining Rules Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the six test scenarios and the demo's `faults` on demand built from UCI Online Retail II, with volumes calibrated as the spec says, and finish Swarmshift: the reserve pool, the fairness limits and the overflow placer. Add the 40-aisle layout and the CSV order import.

**Architecture:**
- A scenario file can `extend` another, so each fault scenario is a few lines over `peak`. The params hash covers every file a scenario reads.
- `swarmshift data build` turns the UCI workbook into one committed demand profile: SKU popularity, lines per order and the intraday arrival shape. Orders are drawn from it with the run's `arrivals` stream. Scenarios without a profile keep the old generator, so the tiny golden logs keep their events.
- The three Swarmshift rules stay inside the policy and read only the observed state. The engine's putaway job learns to lower one pallet at more than one overflow slot.

**Tech Stack:** Python 3.12, uv, SimPy, NumPy, pydantic v2, openpyxl (dev group, for `data build` only), pytest, ruff · bun, React, PixiJS v8, Playwright

**Spec:** `docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md`. Read §5.2 (floor, slotting, the 40-aisle layout), §5.3 (staffing, orders, volume calibration, the CSV import, cycle counts, scenarios), §5.5 (the reserve pool, fairness, the overflow placer), §5.6 (KPI 1 and the fairness check), §5.8 (events) and §5.9 (CLI). The Round 1 proposal ("05 Round 1 Proposal") binds what the prototype promises: "Keep a SKU in one forward slot when the travel saved is more than the congestion and stock-out risk. If not, split it. Free slots go to zones by a demand-based score", and "Fairness limits on consecutive heavy tasks, breaks and shift ends".

**Branch:** `scenarios`, stacked on `data-quality` (PR #4). Its PR targets `main` and opens with "**Merge after #4.**"

**Owners:** Ravindu owns the simulation and the rules, with Claude. Malindu owns the scenario files and calibration with Ravindu.

## Decisions this plan makes (my call; Task 11 writes them into the spec)

1. **Scenario inheritance.** A scenario may say `extends: peak.yaml`. Its mappings merge into the base's key by key, all the way down; lists and plain values replace the base's. Every file names itself, and its paths resolve against its own folder. A cycle or a missing base fails with the file names. The params hash reads the scenario, layout and assumptions files as before, then every base and the demand profile. A scenario with neither keeps its hash.
2. **The demand profile** (`data/demand/uci-online-retail-ii.json`, committed; CC BY 4.0, attributed in the file and the README).
   - Built by `swarmshift data build` from the UCI zip that `swarmshift data fetch` downloads to `data/raw/uci/`, with its SHA-256 pinned.
   - Rows kept: invoices not starting with `C` (cancellations), quantity and price above 0, and stock codes that start with five digits (products, not `POST`, `M`, `BANK CHARGES` and the like).
   - `skus`: the 4,000 most frequent stock codes by invoice lines, with their counts, ties by code.
   - `lines_per_order`: how many invoices have 1, 2, 3… distinct product codes.
   - `intraday`: the share of invoices in each 30-minute bin of the trading day, from the first to the last bin holding at least 0.5% of invoices.
3. **Orders from the profile.**
   - A scenario opts in with `orders: {lines_per_hour: …, demand: ../demand/uci-online-retail-ii.json}`. `lines_per_order` is then not used. Without `demand` the old generator runs unchanged.
   - **Slotting by velocity (spec §5.2: fast movers nearest the front cross-aisle).** Faces are ordered by slot position from the front, then aisle, side and level. The k-th face's SKU gets the k-th most frequent code's count as its weight. With more SKUs than codes, the face at position p of N gets the count of rank floor(p·M/N).
   - **Lines per order** follow the invoice histogram, limited to invoices of at most `trolley_lines` (20) lines, the trolley's capacity (spec §5.3). The profile records the share of invoices left out.
   - **Arrival times** follow a Poisson process whose rate follows the intraday shape, stretched over the shift. Expected lines over the shift equal `lines_per_hour` × shift hours. `surges: [{from: "10:30", minutes: 60, factor: 1.6}]` multiply the rate inside their window, and `orders_pct` scales it all. Times come from inverting the cumulative rate at sums of Exp(1) draws on the `arrivals` stream, rounded to whole milliseconds.
   - **Lines of an order:** distinct SKUs drawn by weight without replacement, on the same stream.
4. **The peak factor** comes from `data/demand/cbsl-port.yaml`: 12 monthly container-handling figures (TEUs) typed from the Port Services table of the CBSL Monthly Economic Indicators, with the issue, page and table named. Peak factor = highest month ÷ mean month. CBSL's site refuses scripted downloads, so the figures are typed from the PDF by hand.
5. **Calibration** (`scripts/calibrate.py`, results in `data/demand/calibration.json`).
   - FIFO pickers' busy share = time from assignment to `task_done` ÷ time present, which is the shift less the break. Measured over training seeds 100 to 109, never the test seeds.
   - `normal`'s `lines_per_hour` is found by bisection to 75% ± 1 point. `peak`'s is normal × the peak factor, and its inbound pallets are normal's × the factor. If peak leaves FIFO pickers below 90% busy, the script says so, and the team decides (spec §5.3). Nothing raises the volume quietly.
6. **Scenarios** (all in `data/scenarios/`): `normal` (18 pickers: W01 to W18, plus the same drivers), `peak`, `absent15`, `scans20`, `spike`, `breakdown` (RT3 out 09:30 to 11:30), `faults` (the breakdown plus 20% missing scans, demo only) and `large` (peak on the 40-aisle layout, demo only). Each fault scenario extends `peak`.
7. **The 40-aisle layout** `data/layouts/large-40-aisle.yaml`: 40 aisles, 25 bays a side, 4 levels (8,000 SKUs), 6 docks, 80 reserve locations of 4 positions, 4 overflow slots per aisle.
8. **CSV import.** `swarmshift run --orders export.csv [--locations locations.csv]`.
   - Order lines: `order_id, sku, qty, created_at`. `created_at` is `HH:MM`, `HH:MM:SS` or an ISO date-time, read as a clock time on the shift's day.
   - An order takes the time of its first line. Orders created before the shift starts wait at 06:00, the overnight backlog. Orders created after it ends are left out, and the CLI says how many.
   - Without `--locations`, `sku` is a layout SKU (`S0001`…). With it, `sku` is the export's own code, and the location master (`sku, aisle, bay, side, level`; bays and levels count from 1) says which face holds it. Two codes on one face, an unknown face, a code with no location, a missing column, or an order over 20 lines exits 2 and names the row. A SKU listed twice in one order becomes one line with the quantities added.
   - `qty` becomes the line's units. Orders get docks and due times as generated ones do. `--orders` can't be combined with `--set orders=`.
   - The params hash and `header.params.orders_file` (the file's name and 8 hex digits of its SHA-256) record the import. Sample files ship in `data/samples/`.
9. **The reserve pool.**
   - The pool is the first R present people (`reserve_size`, default 2) who hold the count licence and at least one other, by most licences, then id.
   - Total stimulus S is the sum of every class's stimulus over the observed waiting work. The pool starts out counting. It is released when S rises above Ŝ (`reserve_release`, default 40, untuned) and goes back when S falls below 0.8·Ŝ.
   - While counting, a pool member is offered only count tasks if one waits. The reason line reads `Cycle count · reserve pool · total stimulus 12 below 40`.
   - Flags from the anomaly detector (PR #8) will put their locations first.
10. **Fairness.**
    - **Heavy work:** pallet tasks (replenish, putaway, unload, load), and pick lists over `heavy_list_kg` (25 kg). Each SKU's unit weight is 0.5, 2 or 8 kg (shares 60%, 30% and 10%), drawn once from a fixed seed, so it is the same in every run.
    - The system counts each person's heavy tasks in a row. A light task or a break resets the count. `PersonView.heavy_in_row` shows it.
    - After `heavy_cap` (3) heavy tasks in a row, Swarmshift offers a light task if one waits that the person can take. Otherwise it offers heavy work anyway, because idling while work waits raises KPI 1.
    - A heavy task that would end after the shift is not offered while other work waits.
    - The summary counts tasks done and heavy tasks done by worker group (the fairness check, spec §5.6).
11. **The overflow placer** (Swarmshift only; when bulk reserve is full).
    - Each aisle's load = pickers seen inside + trucks there + waiting pick lists that visit it.
    - **Larder slot:** the free overflow slot nearest the SKU's recorded face, by reach-truck travel between aisle entries, then lower load.
    - **Travel saved:** the travel from the baselines' slot (nearest to the staging lane) to the face, less the travel from the larder slot.
    - **Congestion and stock-out risk:** `overflow_congestion_s` (30 s, untuned) × the larder aisle's load. A busy aisle makes the truck wait for pickers to clear (time separation), and the face can run out meanwhile, so one term covers both.
    - If the saved travel is at least the risk, the pallet goes to the larder slot. If not, it is split between the two free slots, in two different aisles, with the lowest load, then travel. One free slot left means the larder.
    - Each part is a pallet a replenishment can take. The putaway lifts once and lowers at each slot in turn.
    - A `place` event records the slots, the rule (`nearest`, `larder` or `scatter`) and the reason.
12. **Log schema 1.5.0.** It adds the `place` event, `header.params.orders_file`, and `summary.groups`, with tasks and heavy tasks done by worker group. All are nullable, as with every 1.x addition.

## Global Constraints

- **Tooling:** Python `>=3.12,<3.13` on uv, and bun for web work. openpyxl joins the `dev` group only. Nothing a run needs reads the workbook.
- **Determinism:**
  - The same spec gives byte-identical logs, and no decision iterates over an unordered set.
  - Order drawing uses the existing `arrivals` stream. No stream is added or reordered, so `STREAM_NAMES` is unchanged.
  - SKU weights come from a fixed seed, not the run's, so a seed changes the day, not the warehouse.
- **Policy isolation:** nothing under `src/swarmshift/policies/` imports `swarmshift.sim` or `swarmshift.kpi`. The new rules read `ObservedState`, `PersonView`, `TaskView` and the static `PolicyContext` only.
- **Fair baselines:** FIFO, greedy and Hungarian keep their behaviour. Their overflow stays nearest to the staging lane, and they get no pool and no fairness cap.
- **Data:** the raw UCI and CBSL files live in `data/raw/` (git-ignored). The derived profile, the typed CBSL table and the calibration results are committed with their sources. Simulated results are always labelled as simulated.
- **Log versions:** 1.x additions are nullable with default `None`. This plan sets `1.5.0`. Regenerate `web/src/log/schema.json` and `types.ts` with every model change.
- **Golden logs:** regenerate on purpose only, with the reason in the commit body.
- **Text:** reason lines use ` · `. Worker IDs are synthetic (W01…).
- **Speed:** one `peak` shift runs in under 20 s on a laptop, and its log stays under 5 MB gzipped (spec §5.8, §5.9). `large` must run and render; it has no speed target.
- **Commits:** small, written as `type(scope): description`, with no attribution trailers.

## Review Focus

1. **A broken scenario chain:** a base that doesn't exist, a cycle (`a` extends `b` extends `a`), or a child that replaces `people` while the base's overrides name a worker who is now gone. Each fails at load with the file and field named. Task 2 tests it.
2. **A CSV a real WMS might export:** an order before the shift or after it, a code missing from the location master, two codes on one face, a SKU twice in one order, a missing column, an empty file, more than 20 lines. Each is handled as decision 8 says, and the CLI exit code is 2 with the row named. Task 9 tests it.
3. **A pool that can't fill:** R larger than the qualifying people, a pool member absent, a scenario without counts. The dispatcher then works as before and never waits for count work that will not come. Task 5 tests it.
4. **Overflow with one free slot, or every free slot in one aisle.** The placer takes the larder slot and never splits within one aisle. With no free slot the putaway is still given up with its reason. Task 6 tests it.
5. **Fairness with only heavy work licensed:** a reach-only driver after three pallet tasks. They are still offered pallet work, and are never left idle while it waits. Task 4 tests it.

---

### Task 1: Log schema 1.5.0

**Files:**
- Modify: `src/swarmshift/log/models.py`, `web/src/log/schema.json`, `web/src/log/types.ts`, `tests/log/test_models.py`, `tests/golden/*`

**Interfaces:**
- `SCHEMA_VERSION = "1.5.0"`.
- `PlaceEvent(type="place", t: int, task: str, sku: str, slots: list[str], rule: Literal["nearest", "larder", "scatter"], reason: str)`, in the `Event` union.
- `RunParams.orders_file: str | None = None`.
- `GroupTasks(tasks_done: int, heavy_done: int)`; `RunSummary.groups: dict[str, GroupTasks] | None = None`.

- [ ] **Step 1: Write the failing tests:** `test_place_event_round_trips`, `test_summary_groups_round_trip`, `test_a_1_4_0_log_still_validates` (the `tiny-full-fifo-0` golden read before regenerating), and the version test updated to 1.5.0.
- [ ] **Steps 2–4: Fail, implement, pass.** Run `uv run swarmshift log schema -o web/src/log/schema.json` and `bun run gen:types` in `web/`, then `UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py`. The commit body says the goldens change only by the version.
- [ ] **Step 5: Commit:** `feat(log): add place events and group counts for schema 1.5.0`

---

### Task 2: Scenarios that extend another, and the fault scenarios

**Files:**
- Modify: `src/swarmshift/sim/scenario.py`, `src/swarmshift/sim/engine.py` (`params_hash`), `tests/sim/test_scenario.py`, `tests/sim/test_engine.py`
- Create: `data/scenarios/absent15.yaml`, `scans20.yaml`, `breakdown.yaml`, `faults.yaml`, `tests/sim/test_scenario_files.py`

**Interfaces:**
- `load_scenario(path)` reads `extends`, merges as decision 1 says, then validates. `extends` is not a `ScenarioSpec` field.
- `scenario_sources(path: Path) -> list[Path]`: the files a scenario reads beyond its own, layout and assumptions: its bases in order, then its demand profile.
- `params_hash` updates the digest with `scenario, layout, assumptions` as today, then with each path from `scenario_sources`.

- [ ] **Step 1: Write the failing tests:**
  - `test_a_scenario_extends_its_base`: `absent15` loads with peak's people and `absent == 0.15`.
  - `test_mappings_merge_and_lists_replace`: a child setting `orders: {lines_per_hour: 10}` keeps the base's other order fields; a child's `breakdowns` replaces the base's.
  - `test_paths_resolve_against_each_file`: a base in another folder keeps its own layout path.
  - `test_a_missing_base_is_named` and `test_a_cycle_is_named` (messages name the files).
  - `test_a_base_change_changes_the_hash`, and `test_tiny_keeps_its_hash` (the value from the committed golden header).
  - `test_every_scenario_file_loads` (parametrised over `data/scenarios/*.yaml`).
- [ ] **Steps 2–4: Fail, implement, pass.** Write the four scenario files, each with a comment naming the spec row it implements.
- [ ] **Step 5: Commit:** `feat(sim): let a scenario extend another, and add the fault scenarios`

---

### Task 3: The 40-aisle layout

**Files:**
- Create: `data/layouts/large-40-aisle.yaml`, `data/scenarios/large.yaml`
- Modify: `tests/floor/test_layout.py`, `tests/sim/test_full_floor.py`

- [ ] **Step 1: Write the failing tests:** `test_large_layout_has_8000_faces` (40 aisles, 8,000 faces, 6 docks, 80 reserve locations, 160 overflow slots), and `test_large_runs_an_hour` (an hour of `large` under Swarmshift: work is done, every move ends on a real node).
- [ ] **Steps 2–4: Fail, write the files, pass.**
- [ ] **Step 5: Check it renders.** Write a seed-0 Swarmshift log of `large` and open it in the viewer (`bunx vite preview` and a Playwright screenshot to the scratchpad). Record the wall time and the log size in the ledger.
- [ ] **Step 6: Commit:** `feat(floor): add the 40-aisle layout and its scenario`

---

### Task 4: Fairness: heavy work, the cap and shift ends

**Files:**
- Create: `src/swarmshift/sim/weights.py`, `tests/sim/test_weights.py`, `tests/policies/test_fairness.py`
- Modify: `data/assumptions.yaml`, `src/swarmshift/assumptions.py`, `src/swarmshift/observe/state.py`, `src/swarmshift/sim/world.py`, `src/swarmshift/sim/people.py`, `src/swarmshift/kpi/counters.py`, `src/swarmshift/policies/swarmshift/params.py`, `src/swarmshift/policies/swarmshift/dispatcher.py`, `tests/test_assumptions.py`, `tests/kpi/test_counters.py`

**Interfaces:**
- **Assumptions:** `sku_unit_kg: {values: [0.5, 2.0, 8.0], shares: [0.6, 0.3, 0.1], source: assumption}` → `Assumptions.sku_unit_kg: tuple[float, ...]`, `sku_unit_kg_shares: tuple[float, ...]`; `heavy_list_kg: {value: 25}`; `trolley_lines: {value: 20}` (Task 8 uses it).
- `unit_weights(skus: list[str], kg: tuple[float, ...], shares: tuple[float, ...]) -> dict[str, float]`, from `np.random.default_rng(WEIGHT_SEED)` over the sorted SKUs.
- `TaskView.heavy: bool = False`. `PersonView.heavy_in_row: int = 0`. `ObservedState.shift_end_ms: int | None = None`.
- `World.heavy_run: dict[str, int]`, set on every assignment (override ones too) and reset to 0 when a break ends.
- `SwarmshiftParams.heavy_cap: int = Field(3, ge=1)`.
- `KpiCounters.task_done(group: str | None = None, heavy: bool = False)`; `summary()` fills `groups` when people have groups.

- [ ] **Step 1: Write the failing tests:**
  - `test_weights_are_the_same_for_every_run` and `test_weights_follow_the_shares` (within 2 points on 4,000 SKUs).
  - `test_pallet_tasks_are_heavy_and_light_lists_are_not`, and `test_a_list_over_25_kg_is_heavy`.
  - `test_heavy_in_row_counts_and_resets` (three heavy, then a light resets; a break resets).
  - `test_after_three_heavy_a_light_task_is_offered`, `test_a_reach_only_driver_still_gets_pallet_work` (Review Focus 5), and `test_no_heavy_task_that_would_end_after_the_shift`.
  - `test_summary_counts_tasks_by_group`.
- [ ] **Steps 2–4: Fail, implement, pass.** The reason line gains ` · fairness: 3 heavy in a row` or ` · fairness: shift ends soon` when the rule changed the choice.
- [ ] **Step 5: Run the whole suite and regenerate the goldens if Swarmshift's changed.** Say why in the commit body.
- [ ] **Step 6: Commit:** `feat(policies): limit heavy tasks in a row and near the shift end`

---

### Task 5: The reserve pool

**Files:**
- Modify: `src/swarmshift/policies/base.py` (`PolicyContext.roster`), `src/swarmshift/policies/swarmshift/params.py`, `src/swarmshift/policies/swarmshift/dispatcher.py`, `src/swarmshift/sim/engine.py`, `tests/policies/test_dispatcher.py`

**Interfaces:**
- `PolicyContext.roster: tuple[PersonView, ...] = ()`: the present people at shift start. The engine draws absences before it builds the policy.
- `SwarmshiftParams.reserve_size: int = Field(2, ge=0)`, `reserve_release: float = Field(40.0, gt=0)`.
- `Dispatcher.pool: frozenset[str]`, `Dispatcher.counting: bool`, `Dispatcher.total_stimulus(state) -> float`.

- [ ] **Step 1: Write the failing tests:**
  - `test_pool_is_the_most_licensed_counters` (ties by id; R above the qualifying count takes them all).
  - `test_pool_counts_while_stimulus_is_low`, `test_pool_is_released_above_s_hat` and `test_pool_returns_below_08_s_hat` (and not between 0.8·Ŝ and Ŝ).
  - `test_pool_member_with_no_count_waiting_takes_other_work` (Review Focus 3), and `test_absent_people_are_not_in_the_pool`.
  - `test_reason_names_the_reserve_pool`.
- [ ] **Steps 2–4: Fail, implement, pass.**
- [ ] **Step 5: Commit:** `feat(policies): keep a reserve pool counting until the floor needs it`

---

### Task 6: The overflow placer

**Files:**
- Modify: `src/swarmshift/policies/base.py` (`Placement`, `place_overflow`), `src/swarmshift/policies/swarmshift/__init__.py`, `src/swarmshift/policies/swarmshift/params.py`, `src/swarmshift/sim/jobs.py` (`do_putaway`), `tests/policies/test_overflow.py`, `tests/sim/test_inbound.py`
- Create: `src/swarmshift/policies/swarmshift/overflow.py`

**Interfaces:**
- `Placement(slots: tuple[str, ...], rule: str, reason: str)`, frozen dataclass.
- `Policy.place_overflow(state, sku, origin) -> Placement | None`. The base class returns the nearest slot as `rule="nearest"`.
- `SwarmshiftParams.overflow_congestion_s: float = Field(30.0, ge=0)`.
- `OverflowPlacer(layout, estimator, congestion_s).place(state, sku, origin) -> Placement | None`.

- [ ] **Step 1: Write the failing tests:**
  - `test_baselines_place_nearest_the_staging_lane` (unchanged choice, now a `Placement`).
  - `test_quiet_floor_keeps_the_pallet_in_one_slot_near_its_face` (larder).
  - `test_busy_larder_aisle_splits_the_pallet_across_two_quiet_aisles` (scatter).
  - `test_one_free_slot_means_larder` and `test_never_splits_within_one_aisle` (Review Focus 4).
  - `test_a_split_pallet_lowers_at_both_slots_and_both_feed_replenishment` (engine test on `tiny-docks` with reserve full).
  - `test_place_event_is_logged`.
- [ ] **Steps 2–4: Fail, implement, pass.**
- [ ] **Step 5: Commit:** `feat(policies): place overflow by the larder-or-scatter rule`

---

### Task 7: The demand profile from UCI Online Retail II

**Files:**
- Create: `src/swarmshift/demand/__init__.py`, `src/swarmshift/demand/profile.py`, `src/swarmshift/demand/uci.py`, `tests/demand/test_uci.py`, `data/demand/uci-online-retail-ii.json`
- Modify: `src/swarmshift/cli.py` (`data fetch`, `data build`), `pyproject.toml` (openpyxl in `dev`), `tests/test_cli_run.py`

**Interfaces:**
- `DemandProfile` (pydantic): `source: dict[str, str]`, `skus: list[tuple[str, int]]`, `lines_per_order: dict[int, int]`, `intraday: list[float]` (30-minute bins, summing to 1), `bin_min: int = 30`, `orders: int`, `over_trolley_share: float | None = None`. `load_profile(path) -> DemandProfile`.
- `build_profile(rows: Iterable[UciRow], top: int = 4000) -> DemandProfile`, where `UciRow = tuple[str, str, int, datetime, float]` (invoice, stock code, quantity, date-time, price).
- `read_workbook(zip_path: Path) -> Iterator[UciRow]` (both sheets).
- `UCI_URL`, `UCI_SHA256` constants.

- [ ] **Step 1: Write the failing tests** on hand-made rows: cancellations, non-product codes and zero quantities are dropped; ranks break ties by code; the histogram counts distinct codes per invoice; the intraday shares trim bins under 0.5% at both ends and sum to 1; `read_workbook` reads a two-sheet workbook made in the test.
- [ ] **Steps 2–4: Fail, implement, pass.**
- [ ] **Step 5: Build the real profile.** `uv run swarmshift data fetch && uv run swarmshift data build`. Record its row counts, the number of invoices and the over-20 share in the ledger, and commit the JSON.
- [ ] **Step 6: Commit:** `feat(demand): build the order profile from UCI Online Retail II`

---

### Task 8: Orders from the profile, and the spike

**Files:**
- Create: `src/swarmshift/demand/orders.py`, `tests/demand/test_orders.py`, `data/scenarios/spike.yaml`
- Modify: `src/swarmshift/sim/scenario.py` (`OrdersSpec.demand`, `surges`), `src/swarmshift/sim/engine.py`, `data/scenarios/peak.yaml`

**Interfaces:**
- `SurgeSpec(from_: Clock (alias "from"), minutes: int > 0, factor: float > 0)`; `OrdersSpec.demand: Path | None`, `surges: list[SurgeSpec] = []`, `lines_per_order` required only without `demand`. Surges need a profile.
- `velocity_order(layout) -> list[str]`, `sku_weights(layout, profile) -> dict[str, float]`.
- `generate_orders(scenario, layout, streams, profile, trolley_lines, orders_pct=100) -> list[PickTask]`.

- [ ] **Step 1: Write the failing tests:**
  - `test_velocity_order_puts_front_slots_first`, and `test_weights_stretch_over_more_skus_than_codes`.
  - `test_lines_per_order_never_exceed_the_trolley`.
  - `test_expected_lines_match_lines_per_hour` (mean over 20 seeds within 3%).
  - `test_arrivals_follow_the_intraday_shape` (a two-bin profile puts its share in each half).
  - `test_surge_adds_its_share_in_its_window`, and `test_a_surge_past_the_shift_end_is_cut`.
  - `test_orders_pct_scales_the_profile`, and `test_tiny_still_uses_the_old_generator` (golden unchanged).
- [ ] **Steps 2–4: Fail, implement, pass.** `peak.yaml` switches to the profile at its placeholder volume until Task 10.
- [ ] **Step 5: Commit:** `feat(demand): draw orders from the UCI profile, with surges`

---

### Task 9: The CSV order import

**Files:**
- Create: `src/swarmshift/demand/imports.py`, `tests/demand/test_imports.py`, `data/samples/orders.csv`, `data/samples/locations.csv`, `scripts/make_sample_orders.py`
- Modify: `src/swarmshift/sim/engine.py` (`RunSpec.orders_csv`, `locations_csv`), `src/swarmshift/cli.py` (`--orders`, `--locations`), `tests/test_cli_run.py`

**Interfaces:**
- `Imported(tasks: list[PickTask], backlog: int, after_shift: int)`.
- `read_locations(path, layout) -> dict[str, str]` (export code → layout SKU).
- `read_orders(path, layout, scenario, locations: dict[str, str] | None, trolley_lines: int) -> Imported`.
- Bad input raises `ValueError` naming the file, row and column.

- [ ] **Step 1: Write the failing tests:** one per Review Focus 2 case, plus `test_imported_orders_get_docks_and_due_times`, `test_run_with_sample_orders_is_deterministic`, `test_orders_file_is_in_the_header_and_hash`, and the CLI's exit code 2 with the row named.
- [ ] **Steps 2–4: Fail, implement, pass.**
- [ ] **Step 5: Make the samples:** `uv run python scripts/make_sample_orders.py` writes 300 orders for `peak` from the profile, using the real UCI stock codes as the export's codes, and a location master for them. Run it under each policy once.
- [ ] **Step 6: Commit:** `feat(demand): import orders from a WMS export`

---

### Task 10: Calibration, `normal` and the peak volume

**Files:**
- Create: `scripts/calibrate.py`, `data/demand/cbsl-port.yaml`, `data/demand/calibration.json`, `data/scenarios/normal.yaml`, `tests/demand/test_calibrate.py`
- Modify: `data/scenarios/peak.yaml`

**Interfaces:**
- `busy_share(log: RunLog, role: str = "pick") -> float`.
- `peak_factor(path: Path) -> float`.

- [ ] **Step 1: Write the failing tests:** `test_busy_share_counts_assignment_to_done` (a hand-built log), `test_busy_share_leaves_out_the_break`, `test_peak_factor_is_max_over_mean`, `test_peak_factor_refuses_a_short_year`.
- [ ] **Steps 2–4: Fail, implement, pass.**
- [ ] **Step 5: Type the CBSL table** into `cbsl-port.yaml` from the PDF in `data/raw/cbsl/`. If the PDF isn't there, stop and ask for it: the site refuses scripted downloads.
- [ ] **Step 6: Calibrate.** `uv run python scripts/calibrate.py`. Set `normal` and `peak` from its output. If peak leaves FIFO pickers below 90% busy, stop and report it, as the spec says.
- [ ] **Step 7: Commit:** `feat(scenarios): calibrate normal and peak volumes`

---

### Task 11: Measurements, spec and README

**Files:**
- Modify: the spec (§5.2, §5.3, §5.5, §5.6, §5.8, §5.9, §7, §8), `README.md`

- [ ] **Step 1: Measure** every scenario under each policy at seed 0: wall time, log size, picks done, KPI 1 to 4, larder and scatter counts, the pool's counts, and the heavy share by group. Save the rows to the plan's workspace.
- [ ] **Step 2: Write the decisions into the spec** as 5 Dec calls, and add the README's data section (UCI attribution, the CBSL source, `data fetch` and `data build`, the CSV import).
- [ ] **Step 3: Commit:** `docs(spec): record the demand and scenario decisions`
