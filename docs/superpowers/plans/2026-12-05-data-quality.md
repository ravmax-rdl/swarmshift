# Data Quality and the Observed State Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the system's view of the floor imperfect, the way the spec says it is. Scans go missing, recorded locations are wrong, vehicles break down and are reported late, people are absent or on break, temporary staff are slower, and a supervisor can override the plan. Every error is labelled in the log as ground truth, and KPI 4 is measured.

**Architecture:**
- Every scan goes through one `World.scan` call. It draws whether the scan is lost, logs it either way, and updates only the observed side: who the system sees as free, and who it sees in each aisle.
- A new `Records` object keeps the WMS's recorded face for each SKU apart from the true one. Picks route by records, and a pick at a wrong record pays the search penalty. A seen count scan fixes the record.
- Breakdowns, absences, breaks and overrides are scenario sections. Each one is a SimPy process or a start-of-shift draw from its own random stream, so a change at time t leaves the log before t identical.

**Tech Stack:** Python 3.12, uv, SimPy, NumPy, pydantic v2, pytest, ruff · bun, React, PixiJS v8, json-schema-to-typescript, Playwright

**Spec:** `docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md`. Read §5.2 (speeds, the search penalty), §5.3 (people, breaks, scan and location errors, scenarios, overrides), §5.4 (true and observed state), §5.6 (KPI 1 and KPI 4, unseen-picker catches), §5.8 (`scan`, `pick`, `override` and `vehicle` events, determinism, the branch-prefix test) and §5.9 (run parameters and their bounds). The Round 1 proposal ("05 Round 1 Proposal") binds what the prototype promises.

**Branch:** `data-quality`, stacked on `vehicles` (PR #3). Its PR targets `main` and opens with "**Merge after #3.**"

**Owners:** Ravindu owns the simulation, with Claude. Gihan owns Task 12 (the viewer).

## Scope

**In this plan:**
- scans of five kinds, missing scans with the 3-minute radio-in, duplicate scans, and what the observed state learns from scans;
- wrong recorded locations with the search penalty, record fixes by seen count scans, count mismatches, and KPI 4;
- reach-truck and forklift breakdowns, reported after 2 minutes;
- absences, staggered breaks, and the temporary-staff slowdown;
- scripted overrides (`reassign`, `send_vehicle`) in scenario files and on a run, with the branch-prefix test;
- the run parameters `absent_pct` and `scans_missing_pct` on the CLI (`--set`) and the API, and `--overrides`;
- log schema 1.4.0, and the viewer drawing breaks, searches, down vehicles and absent people.

**In later plans:**
1. **Demand, scenarios and Swarmshift's remaining rules (PR #5):** UCI and CBSL data, calibration, the CSV import, the six scenario files plus `faults` (each a few lines over `peak`), the 40-aisle layout, the reserve pool (which counts flagged locations first), the fairness cap (breaks respected) and the overflow placer.
2. **ML (PR #8):** the anomaly detector and its fixed rule, `flag` events, the last-scanned location hint, and flags raising counts. This plan only produces the scans and the ground-truth labels they are scored against.
3. **Viewer (PR #7):** override cards, the what-if and branch controls, and "returns both ids" for a branch.

## Decisions this plan makes (my call; Task 13 writes them into the spec)

1. **Scans.**
   - Five kinds: `check_in` and `check_out` at an aisle, `pick` and `count` at a face, and `done` where a task ends.
   - Each scan is lost with probability `scans_missing` (scenario, default 0; at most 0.5), one draw per scan from the `scans` stream. A lost scan is still logged, with `missing: true`.
   - The location of a face is written `A03.s07.L2` (slot, side, level), from a new `Face.id`.
2. **What the observed state learns from scans.**
   - **Free people.** A person is seen as free at their `done` scan. If it is lost, they radio in `radio_in_s` (180 s) later and are seen then. Until then they wait with reason `radio`, which is not blocked time. They are truly free, so KPI 1 counts them while work waits.
   - **Aisle occupancy.** The system places each person by their last seen scan. A `check_in`, `pick` or `count` scan puts them in that scan's aisle, and a `check_out` or `done` scan takes them out. A lost check-out leaves a person seen inside until their next seen scan, and a lost check-in hides them until a pick scan shows them.
   - **Trucks at gates and back-outs stay exact.** Each is a request the handheld retries until the system answers, not a one-shot scan. That settles the PR #3 ruling that left them exact "until PR #4".
   - **Task completion.** It comes from the `done` scan, and the next export reconciles a lost one. No policy reads tasks in progress, so this changes only the log.
3. **Wrong recorded locations.**
   - At shift start, `wrong_location_share` (5%) of SKUs, rounded down to an even number, are drawn from the `wrong_locations` stream and paired off. Each pair swaps true faces, so each record names its partner's face. Partners come from the whole floor. A face still holds exactly one SKU.
   - A pick list is routed by the records in force when it becomes visible, which is what the WMS prints.
   - At a face where the SKU isn't, the picker pays the search penalty: `search_penalty_s` (180 s), times `temporary_search_factor` (1.5) for temporary staff. The log shows it as a `pick` event with `wrong_location: true`, and KPI 4 counts it. The line is then owed at the true face. That aisle joins the end of the list, or the line joins the aisle's owed lines if the aisle is still on the list. The pick there is normal, and its `pick` scan carries the ground-truth label `wrong_location`.
   - A replenishment goes to the SKU's true face, because the driver reads the face label.
4. **Counts and records.** A count scans the SKU that is truly at the location. If that scan is seen and the location belongs to a swapped pair, both records are fixed. The counter found the other SKU, and the WMS re-slots both. A lost count scan fixes nothing. On 2% of count scans (`count_mismatch_share`, from the `mismatches` stream), the counted quantity is off by 1 to 3 units, and the scan is labelled `mismatch`. Without face stock, a count scan carries no quantity and no mismatch.
5. **Duplicate scans.** 1% of the `pick` and `count` scans that arrive (`duplicate_scan_share`, from the `duplicates` stream) arrive again 1 s later, labelled `duplicate`. A duplicate changes nothing the system sees. Only SKU scans are duplicated, because those are what the anomaly detector reads.
6. **Breakdowns.**
   - A scenario lists `breakdowns: [{vehicle: RT3, from: "09:30", until: "11:30"}]`.
   - A parked vehicle goes down at `from`. A vehicle in use goes down when its driver next parks it, and the driver must park it after the current task.
   - The `vehicle down` event is logged when it goes down, and `reported_down` follows `breakdown_report_s` (120 s) later. Until then the observed state still counts it free. At `until` it is repaired (`up`), and the system sees that at once.
   - The pool reserves by the true state. So a policy can assign work for a vehicle that only looks free, and the driver then waits at parking with reason `vehicle`. A down vehicle is not idle in KPI 1.
7. **Absences.** `absent` (scenario, at most 0.5) is the share of all people who are absent. At shift start, `floor(share × n)` people are drawn from the `absences` stream. They have no worker, they are never free or idle, and their header entry carries `absent: true`.
8. **Breaks.**
   - `breaks: {starts: ["10:15", "10:45", "11:15"], length_min: 30}`. Person k in id order, absent or not, is in group k mod 3, so groups don't shift with absences.
   - A person goes on break at their start time, or after their current task if busy. They park any vehicle first, walk to the depot, and wait `length_min` with reason `break`.
   - The system knows the schedule, so a person on break is not free. KPI 1 skips them.
9. **Temporary staff** hold only the pick licence (checked when the scenario loads). Their pick time is multiplied by `temporary_pick_factor` (1.15), and their search penalty by 1.5.
10. **Overrides.**
    - `overrides: [{t: "10:42", type: reassign, task: T0123, worker: W07}, {t: "09:40", type: send_vehicle, vehicle: RT3, to: D2}]`, at most 20 in all.
    - **`reassign`** takes a waiting task (visible and unassigned) off the queue and gives it to the worker as their next task, or straight away if they are free. The assign event's policy is `override` and its reason is `Supervisor override`.
    - **`send_vehicle`** sends the vehicle's driver to node `to` after their current task, still riding. They become free there.
    - An override that can't apply at its time is logged as rejected, with a reason naming the task, worker or vehicle: no such task, not in the WMS yet, already done, already assigned, cancelled, worker absent, no licence, vehicle parked, vehicle down.
    - A run can add overrides (`RunSpec.overrides`, `--overrides file.yaml`). The resolved list goes into the header and the params hash only when it is non-empty, so other runs keep their hashes.
11. **Run parameters.** `RunSpec.absent_pct` and `scans_missing_pct` (0 to 50, `None` = the scenario's) override the scenario's shares. `swarmshift run --set staff_absent=0.2 --set scans_missing=0.2 --set orders=1.3` sets them as fractions, as spec §5.9 writes it. The API takes `absent_pct`, `scans_missing_pct` and `overrides`, reports their bounds, and names runs `…-a15`, `…-m20` and `…-x<hash>`.

## Global Constraints

- **Tooling:** Python `>=3.12,<3.13` on uv, and bun for web work.
- **Determinism:**
  - The same spec gives byte-identical logs, and no decision iterates over an unordered set.
  - New randomness gets new streams appended to `STREAM_NAMES`: `duplicates` and `mismatches`. Scan drops, absences and wrong locations use the existing `scans`, `absences` and `wrong_locations` streams.
  - A draw is made whether or not its outcome matters (for example the duplicate draw for a lost scan), so one rate never shifts another stream.
  - An override at time t leaves every event before t identical (Task 9 tests it).
- **Policy isolation:** nothing under `src/swarmshift/policies/` imports `swarmshift.sim` or `swarmshift.kpi`. Policies decide from `ObservedState` only.
- **Fair baselines:** every policy sees the same `ObservedState`, built from the same scans. No policy gets a radio delay or data the others lack.
- **KPI 1:** only truly free people count, and people on break or absent never do. A down vehicle never counts.
- **KPI 2:** `radio`, `break`, `vehicle` and `assignment` waits are not blocked time.
- **KPI 4:** pick visits to a face where the SKU truly isn't, counted on the true state.
- **Log versions:** 1.x additions are nullable with default `None`. This plan sets `1.4.0`. Regenerate `web/src/log/schema.json` and `types.ts` with every model change.
- **Golden logs:** regenerate on purpose only, with the reason in the commit body.
- **Text:** reason lines use ` · `. Worker IDs are synthetic (W01…).
- **Speed:** one full `peak` shift runs in under 20 s on a laptop (spec §5.9). The log stays under 5 MB gzipped (spec §5.8).
- **Commits:** small, written as `type(scope): description`, with no attribution trailers.

## Review Focus

1. **Every fault at its bound at once:** 50% of scans lost, 50% of people absent, a breakdown, and overrides, under each policy. The run finishes, every task ends done, cancelled or open, and every agent ends on a real node. Task 11 tests it.
2. **A lost `done` scan just before a break or at shift end.** The radio wait and the break don't overlap or double-count, and the log closes with the radio wait cut at shift end. Task 8 tests it.
3. **An override that never becomes valid:** a task that never exists, an absent worker, a parked or down vehicle, a task already done. Each is logged as rejected with a reason naming it, and nothing crashes. At load, an unknown worker, vehicle or node, or a time outside the shift, fails with a message naming the field. Task 9 tests it.
4. **The only vehicle of a kind breaks down** while its only licensed driver is mid-task, or while a driver walks to parking for it. The driver waits with reason `vehicle` until the repair, nothing deadlocks, and KPI 1 never counts the down vehicle. Task 6 tests it.
5. **A swapped pair whose faces share an aisle, or a count that fixes a record while a picker is mid-search.** Each record is fixed once, each line is picked exactly once at its true face, and no line is lost. Tasks 4 and 5 test it.

---

### Task 1: Log schema 1.4.0

**Files:**
- Modify: `src/swarmshift/log/models.py`, `src/swarmshift/log/writer.py` (if it holds the version), `web/src/log/schema.json`, `web/src/log/types.ts`, `tests/log/test_models.py`, `tests/golden/*`

**Interfaces:**
- `SCHEMA_VERSION = "1.4.0"`.
- `WaitReason` adds `"break"` and `"radio"`.
- `ScanKind = Literal["check_in", "check_out", "pick", "count", "done"]`, `Truth = Literal["wrong_location", "duplicate", "mismatch"]`.
- `ScanEvent(type="scan", t: int, agent: str, kind: ScanKind, location: str, missing: bool, task: str | None = None, sku: str | None = None, qty: int | None = None, truth: list[Truth] | None = None)`.
- `OverrideEvent(type="override", t: int, spec: dict[str, str], applied: bool, reason: str)`.
- `PickEvent` gains `face: str | None = None` and `wrong_location: bool | None = None`.
- `AgentInfo` gains `absent: bool | None = None`.
- `RunParams` gains `absent_pct: int | None = None`, `scans_missing_pct: int | None = None` and `overrides: list[dict[str, str]] | None = None`.
- `KpiEvent` gains `wrong_location_picks: int | None = None`. `RunSummary` gains `wrong_location_picks` and `unseen_picker_catches`, both `int | None = None`.

- [ ] **Step 1: Write the failing tests:** `test_scan_and_override_events_round_trip`, `test_a_1_3_0_log_still_validates` (the committed `tiny-full-fifo-0` golden, read before regenerating), `test_schema_version_is_1_4_0`.
- [ ] **Steps 2–4: Fail, implement, pass.** Run `uv run swarmshift log schema` and `bun run gen:types` in `web/`, then regenerate the goldens with `UPDATE_GOLDEN=1`. The commit body says they change only by the version and the new null fields.
- [ ] **Step 5: Commit:** `feat(log): add scan and override events for schema 1.4.0`

---

### Task 2: Assumptions, scenario sections and their checks

**Files:**
- Modify: `data/assumptions.yaml`, `src/swarmshift/assumptions.py`, `src/swarmshift/sim/scenario.py`, `src/swarmshift/sim/rng.py`, `tests/sim/test_scenario.py`, `tests/test_assumptions.py`

**Interfaces:**
- **Assumptions** (all `source: assumption` unless noted):
  - `wrong_location_share` 0.05;
  - `duplicate_scan_share` 0.01;
  - `count_mismatch_share` 0.02;
  - `search_penalty_s` 180;
  - `temporary_search_factor` 1.5;
  - `temporary_pick_factor` 1.15;
  - `radio_in_s` 180;
  - `breakdown_report_s` 120.
- **`STREAM_NAMES`** gains `"duplicates"` and `"mismatches"` at the end.
- **Scenario sections:**
  - `ScenarioSpec.absent: float = Field(0.0, ge=0, le=0.5)` and `scans_missing: float = Field(0.0, ge=0, le=0.5)`;
  - `breaks: BreaksSpec | None`, with `BreaksSpec(starts: list[Clock] (min 1), length_min: int > 0)`;
  - `breakdowns: list[BreakdownSpec] = []`, with `BreakdownSpec(vehicle: str, from_: Clock (alias "from"), until: Clock)`;
  - `overrides: list[Override] = []`, where `Override` is a union on `type` of `ReassignOverride(t, type="reassign", task, worker)` and `SendVehicleOverride(t, type="send_vehicle", vehicle, to)`.
- **`fleet_ids(vehicles: VehiclesSpec | None) -> list[str]`** moves from the engine's `_fleet` into `scenario.py`, so the checks can use it.
- **Checks**, each raising a `ValueError` that names the field:
  - temporary staff hold only `pick`;
  - break starts, breakdown and override times fall inside the shift;
  - a breakdown's `from` is before its `until`, and its vehicle is in the fleet;
  - an override's worker is one of the people and its vehicle is in the fleet;
  - a `send_vehicle` target is a node of the layout (checked in `_check_floor` with `load_layout`);
  - at most 20 overrides.

- [ ] **Step 1: Write the failing tests:**
  - `test_new_assumptions_load_with_their_values`
  - `test_temporary_staff_hold_only_the_pick_licence`
  - `test_a_breakdown_names_a_vehicle_in_the_fleet`
  - `test_a_breakdown_ends_after_it_starts`
  - `test_an_override_names_a_known_worker_vehicle_and_node` (parametrized over the three)
  - `test_times_outside_the_shift_are_refused` (break start, breakdown, override)
  - `test_at_most_twenty_overrides`
  - `test_shares_above_half_are_refused` (`absent`, `scans_missing`)
- [ ] **Steps 2–4: Fail, implement, pass.** The goldens change only by the header's assumptions; regenerate them.
- [ ] **Step 5: Commit:** `feat(sim): add the data-quality assumptions and scenario sections`

---

### Task 3: Scans, and what the system learns from them

**Files:**
- Create: `tests/sim/test_scans.py`
- Modify: `src/swarmshift/floor/layout.py` (`Face.id`), `src/swarmshift/sim/world.py`, `src/swarmshift/sim/people.py`, `src/swarmshift/sim/jobs.py`, `src/swarmshift/kpi/counters.py`, `src/swarmshift/sim/engine.py`, `tests/support.py`

**Interfaces:**
- `Face.id -> str`, for example `A03.s07.L2`.
- `World.scan(agent: str, kind: str, location: str, *, aisle: str | None = None, task: str | None = None, sku: str | None = None, qty: int | None = None, truth: list[str] | None = None) -> bool`:
  1. It draws a loss from `streams.scans` against `World.scans_missing`, and for `pick` and `count` a duplicate from `streams.duplicates`.
  2. It emits the `ScanEvent`, plus the duplicate copy 1 s later when the scan arrived.
  3. If the scan arrived, it moves the person's seen aisle (`World.seen_at: dict[str, str | None]`), keeps `seen[aisle]` and `occupancy` in step, and calls `refresh_gate` for any aisle whose occupants changed.
  4. It returns whether the scan arrived.
- `World.check(aisle_id, delta, who)` keeps the true `inside` sets, scans `check_in` or `check_out`, and always calls `refresh_gate`, because the driver's check waits on the true state.
- Pick lines scan `pick` at the face after each line, and count stops scan `count` (Task 5 adds quantities).
- **`worker`:** after each task, it scans `done` at the node where the task ended. If the scan is lost, the person waits `radio_in_s` with reason `radio` on the mover in use, and only then joins `free_people`.
- **KPIs:** `KpiCounters.catch()` is called wherever a `SafetyCheckEvent` is emitted, and the summary fills `unseen_picker_catches`.
- `tests/support.py` gains `assumptions_with(tmp_path, **values) -> Path`, which writes a copy of `data/assumptions.yaml` with some values replaced, and `scenario_with(tmp_path, base: dict, **sections) -> Path`.

- [ ] **Step 1: Write the failing tests:**
  - `test_every_scan_is_logged_even_when_missing`
  - `test_without_missing_scans_the_seen_occupants_are_the_true_ones`, on a crowded tiny run.
  - `test_a_lost_check_out_keeps_a_picker_seen_until_their_next_scan`
  - `test_a_pick_scan_shows_a_picker_whose_check_in_was_lost`
  - `test_a_lost_done_scan_hides_a_free_person_until_they_radio_in`: a `radio` wait of 180 s, and their next `assign` comes no earlier.
  - `test_duplicate_scans_follow_one_second_later_labelled`
  - `test_scan_losses_do_not_move_other_streams`: the same seed at `scans_missing` 0 and 0.3 gives the same arrivals.
  - `test_driver_checks_count_as_unseen_picker_catches`
- [ ] **Steps 2–4: Fail, implement, pass.** Regenerate the goldens: they gain scan events, and nothing else moves.
- [ ] **Step 5: Commit:** `feat(sim): scan every check, pick and finish, and let scans go missing`

---

### Task 4: Wrong recorded locations, the search penalty and temporary staff

**Files:**
- Create: `src/swarmshift/sim/records.py`, `tests/sim/test_records.py`
- Modify: `src/swarmshift/sim/world.py` (routing at visibility), `src/swarmshift/sim/jobs.py`, `src/swarmshift/sim/engine.py`, `src/swarmshift/kpi/counters.py`, `tests/sim/test_wrong_locations.py` (create)

**Interfaces:**
- `Records(layout: Layout, share: float, rng: np.random.Generator)` with these members:
  - `recorded(sku) -> Face`, `true(sku) -> Face`, `is_wrong(sku) -> bool`;
  - `sku_at(face_id) -> str`, the SKU truly at a face;
  - `fix_at(face_id) -> tuple[str, ...]`, which fixes the pair a face belongs to and returns the SKUs fixed (empty if none);
  - `wrong() -> tuple[str, ...]`, sorted.
- **Pair draw:** `k = 2 * floor(share * n / 2)` SKUs, drawn with `rng.choice(sorted skus, k, replace=False)` and paired in draw order.
- **Routing at visibility.** `World.show` builds `stops_by_aisle` and `aisle_order` for a pick task from `records.recorded`, at the export tick. `PickLine.slot` and `.aisle` stay the generated (recorded-at-start) values and are no longer read for routing.
- **`do_pick_task`:**
  - A line whose SKU is not at its recorded face stops there for the search penalty and emits `PickEvent(face=recorded id, wrong_location=True)`, timed over the search.
  - The line is then owed at the true face, as decided above.
  - A normal pick emits `PickEvent(face=true id, wrong_location=False)`. Its pick scan carries `truth=["wrong_location"]` when the SKU's record is wrong at that moment.
- **Pick time:** multiplied by `temporary_pick_factor` for temporary staff, and the search penalty by `temporary_search_factor`.
- **`World.raise_replenish`** sends the truck to `records.true(sku)`.
- **KPI 4:** `KpiCounters.wrong_location()` fills `wrong_location_picks` in KPI events and the summary.

- [ ] **Step 1: Write the failing tests:**
  - `test_five_percent_of_skus_are_swapped_in_pairs` (4,000 SKUs → 200; 20 → 0; each face still holds one SKU)
  - `test_fixing_one_face_fixes_both_records_of_its_pair`
  - `test_a_picker_at_a_wrong_record_searches_then_picks_at_the_true_face` (180 s, then a pick at the true face)
  - `test_temporary_staff_search_longer_and_pick_slower` (270 s, and the pick time ×1.15 on the same draw)
  - `test_kpi_4_counts_visits_to_wrong_records`
  - `test_a_pair_in_one_aisle_is_picked_once` (Review Focus 5)
  - `test_every_line_is_picked_exactly_once_at_its_true_face`, on a scenario with `wrong_location_share` 0.3 under each policy.
- [ ] **Steps 2–4: Fail, implement, pass.** The goldens don't change, because 5% of 20 SKUs rounds down to none. The commit body says so.
- [ ] **Step 5: Commit:** `feat(sim): record 5% of faces wrongly, with the search penalty and KPI 4`

---

### Task 5: Count scans: record fixes and count mismatches

**Files:**
- Modify: `src/swarmshift/sim/jobs.py` (`do_count`), `src/swarmshift/sim/world.py`, `tests/sim/test_counts.py`

**Interfaces:**
- Each counted face scans `count` with `sku=records.sku_at(face)` and `qty=stock.units[sku]` (or `None` without stock).
- **Mismatch:** a mismatch draw from `streams.mismatches` per count scan, and a size draw (1 to 3) and sign draw every time, so the stream stays aligned. A mismatch shifts `qty`, using `+size` when `-size` would go below 0, and adds `"mismatch"` to `truth`.
- **Fix:** if the scan arrived, `records.fix_at(face)` runs. A face of a swapped pair also gets `"wrong_location"` in its count scan's truth.

- [ ] **Step 1: Write the failing tests:**
  - `test_a_seen_count_fixes_a_wrong_record`: the next pick of that SKU goes straight to its true face.
  - `test_a_lost_count_scan_fixes_nothing`
  - `test_two_percent_of_count_scans_mismatch_and_are_labelled` (on a long sweep)
  - `test_counts_without_stock_carry_no_quantity`
  - `test_a_count_mid_search_fixes_once_and_the_line_is_picked_once` (Review Focus 5)
- [ ] **Steps 2–4: Fail, implement, pass.** Regenerate the full-floor goldens: count scans gain quantities.
- [ ] **Step 5: Commit:** `feat(sim): fix records from seen count scans and inject count mismatches`

---

### Task 6: Breakdowns

**Files:**
- Create: `tests/sim/test_breakdowns.py`
- Modify: `src/swarmshift/sim/vehicles.py`, `src/swarmshift/sim/flows.py` (`breakdowns` process), `src/swarmshift/sim/people.py`, `src/swarmshift/sim/engine.py`

**Interfaces:**
- `Vehicle` gains `failing: bool` and `reported_down: bool`. `free` stays true-state (parked, up, unreserved).
- New `Vehicle.seen_free` means parked, unreserved and not reported down.
- **`VehiclePool`:**
  - `free_count(kind)` counts `seen_free` (the observed state);
  - `reserve(kind)` still uses `free`;
  - `strike(vehicle)`: down now if parked, else `failing`;
  - `park(vehicle)` takes a failing vehicle down;
  - `repair(vehicle)`.
  - Each change emits its `vehicle` event and keeps KPI 1 in step.
- **`breakdowns(world, scenario)`:** at `from` it strikes the vehicle. A report process emits `reported_down` `breakdown_report_s` after the vehicle goes down, if it is still down. At `until` it repairs the vehicle and calls `world.wake()`.
- **`worker`:** a rider whose vehicle is `failing` parks it before choosing again.

- [ ] **Step 1: Write the failing tests:**
  - `test_a_parked_vehicle_breaks_down_and_is_reported_two_minutes_later`
  - `test_until_reported_it_still_looks_free_and_its_driver_waits_at_parking`
  - `test_a_vehicle_in_use_breaks_down_when_its_driver_parks_it`
  - `test_a_down_vehicle_is_not_idle_in_kpi_1`
  - `test_the_only_reach_truck_down_with_its_only_driver_mid_task` (Review Focus 4)
  - `test_repair_brings_it_back_and_work_resumes`
- [ ] **Steps 2–4: Fail, implement, pass;** the goldens are unchanged (no breakdowns in them).
- [ ] **Step 5: Commit:** `feat(sim): break vehicles down and report them two minutes late`

---

### Task 7: Absences

**Files:**
- Create: `tests/sim/test_people_faults.py`
- Modify: `src/swarmshift/sim/engine.py`, `src/swarmshift/sim/world.py`

**Interfaces:**
- `absent_people(people: list[PersonSpec], share: float, rng) -> frozenset[str]`: `floor(share × n)` ids drawn from the id-sorted list without replacement.
- **Engine:** absent people get `AgentInfo(absent=True)`, no worker and no mover. `World.absent` holds their ids.

- [ ] **Step 1: Write the failing tests:**
  - `test_fifteen_percent_are_absent_and_never_work`
  - `test_absences_are_drawn_per_seed`
  - `test_absent_people_are_never_idle_in_kpi_1`
  - `test_no_one_absent_by_default`
- [ ] **Steps 2–4: Fail, implement, pass;** the goldens are unchanged.
- [ ] **Step 5: Commit:** `feat(sim): sample absent people per seed`

---

### Task 8: Breaks

**Files:**
- Modify: `src/swarmshift/sim/people.py`, `src/swarmshift/sim/world.py`, `src/swarmshift/sim/engine.py`, `data/scenarios/peak.yaml`, `tests/sim/test_people_faults.py`

**Interfaces:**
- `break_starts(people: list[PersonSpec], spec: BreaksSpec, at_s) -> dict[str, float]`, keyed by person id: group k mod len(starts) in id order.
- **`worker`:** a pending break is taken at the loop's top once its time has come.
  - It parks any vehicle, walks to the depot, waits `length_min` with reason `break`, and is out of `free_people` and KPI-free throughout.
  - While waiting for assignment, the person waits on their waiter or the break time, whichever comes first.
- `peak.yaml` gains `breaks: {starts: ["10:15", "10:45", "11:15"], length_min: 30}`.

- [ ] **Step 1: Write the failing tests:**
  - `test_breaks_are_staggered_in_three_groups_by_id`
  - `test_a_busy_person_finishes_their_task_then_takes_the_break`
  - `test_a_rider_parks_before_the_break`
  - `test_time_on_break_is_not_idle`
  - `test_a_lost_done_scan_before_a_break` (Review Focus 2: the radio wait comes first, then the full break; no overlap)
  - `test_a_radio_wait_open_at_shift_end_closes_cleanly`
- [ ] **Steps 2–4: Fail, implement, pass;** the goldens are unchanged (their shifts end before 10:15).
- [ ] **Step 5: Commit:** `feat(sim): give everyone a staggered 30-minute break`

---

### Task 9: Overrides

**Files:**
- Create: `src/swarmshift/sim/overrides.py`, `tests/sim/test_overrides.py`
- Modify: `src/swarmshift/sim/engine.py` (`RunSpec.overrides`, header, `params_hash`), `src/swarmshift/sim/world.py` (`done`, `assignee`, `held`, `sent`), `src/swarmshift/sim/people.py`

**Interfaces:**
- `RunSpec.overrides: tuple[Override, ...] = ()`. The resolved list is the scenario's plus the run's, sorted stably by time, at most 20. It is checked against the scenario with the same checks as Task 2, raising `ValueError`.
- `overrides(world, items: list[Override]) -> SimGen` applies each at its time and emits `OverrideEvent(spec=<the override as strings>, applied, reason)`.
- **World state:**
  - `World.done: set[str]` and `World.assignee: dict[str, str]`;
  - `World.hold(task_id, worker)` takes a task off the queue (assigned, and KPI waiting −1) and queues it in `held[worker]`;
  - `World.sent: dict[str, str]`, person id → node.
- **`worker`:** before asking the policy, it takes its oldest held task. That assignment's event has `policy="override"` and `reason="Supervisor override"`, and it skips the waiting-list check. After a task, it drives to its `sent` node, still riding.
- **Header and hash:** `RunParams.overrides` is the resolved list when non-empty, and `params_hash` includes it only then.

- [ ] **Step 1: Write the failing tests:**
  - `test_reassign_gives_a_waiting_task_to_the_named_worker`
  - `test_reassign_to_a_busy_worker_waits_for_their_task_to_end`
  - `test_rejected_overrides_name_why` (parametrized: no such task, not in the WMS yet, already done, already assigned, cancelled, absent worker, no licence, parked vehicle, down vehicle)
  - `test_send_vehicle_moves_its_driver_after_the_task`
  - `test_the_log_before_an_override_is_identical` (the branch-prefix test, spec §5.8)
  - `test_runs_without_overrides_keep_their_hash`
  - `test_overrides_go_into_the_header`
- [ ] **Steps 2–4: Fail, implement, pass;** the goldens are unchanged.
- [ ] **Step 5: Commit:** `feat(sim): apply scripted overrides and log them applied or rejected`

---

### Task 10: Run parameters on the CLI and the API

**Files:**
- Modify: `src/swarmshift/sim/engine.py`, `src/swarmshift/cli.py`, `src/swarmshift/api/app.py`, `src/swarmshift/api/jobs.py`, `tests/test_cli.py`, `tests/api/test_app.py`

**Interfaces:**
- **`RunSpec`** gains `absent_pct: int | None = Field(None, ge=0, le=50)` and `scans_missing_pct: int | None = Field(None, ge=0, le=50)`. When set, each replaces the scenario's share. Both go into `RunParams` and the hash, and only when set.
- **CLI:**
  - `--set KEY=VALUE`, repeatable, with keys `staff_absent` and `scans_missing` (0 to 0.5) and `orders` (0.5 to 2.0, the same as `--orders-pct`);
  - an unknown key or an out-of-range value exits 2, naming it;
  - `--overrides FILE`, a YAML list of overrides.
- **API:**
  - `RunRequest` gains `absent_pct`, `scans_missing_pct` and `overrides: list[Override] = Field([], max_length=20)`;
  - `/api/options` bounds add `absent_pct` and `scans_missing_pct` as `[0, 50]`;
  - `run_id_for` appends `-a{n}`, `-m{n}` and `-x{first 8 hex of sha256 of the overrides' JSON}` when set.

- [ ] **Step 1: Write the failing tests:**
  - `test_set_staff_absent_and_scans_missing`
  - `test_set_refuses_unknown_keys_and_out_of_range_values`
  - `test_overrides_file_is_applied`
  - `test_api_takes_absence_missing_scans_and_overrides`
  - `test_api_run_ids_name_what_changed`
  - `test_options_report_the_new_bounds`
- [ ] **Steps 2–4: Fail, implement, pass.**
- [ ] **Step 5: Commit:** `feat(cli): set absence, missing scans and overrides on a run`

---

### Task 11: Every fault at once, and peak measured again

**Files:**
- Modify: `tests/sim/test_full_floor.py`, `data/scenarios/peak.yaml` (breaks, from Task 8)

**Interfaces:** none new.

- [ ] **Step 1: Write the tests:**
  - `test_every_fault_at_its_bound_still_finishes` (Review Focus 1). It runs a 2-hour `peak`-staffed scenario with `scans_missing` 0.5, `absent` 0.5, RT1 down for an hour and two overrides, under each policy. Each finishes tasks, every task ends done, cancelled or open, and every move ends on a layout node.
  - `test_peak_with_faults_runs_under_twenty_seconds` (slow).
  - The existing peak tests keep passing with breaks.
- [ ] **Step 2: Run both suites.** Then measure `peak` per policy at seed 0, plus `peak` with `--set scans_missing=0.2`, `--set staff_absent=0.15` and an RT3 breakdown 09:30–11:30. Record the wall time, log size, KPIs 1 to 4 and the unseen-picker catches in the workspace for the PR body.
- [ ] **Step 3: Commit:** `test(sim): run every fault at its bound under each policy`

---

### Task 12: The viewer draws breaks, searches, down vehicles and absences

**Files:**
- Modify: `web/src/replay/timeline.ts`, `web/src/floor/draw.ts`, `web/src/floor/FloorView.tsx`, `web/tests/timeline.test.ts`, `web/tests/draw.test.ts`, `web/e2e/smoke.spec.ts`

**Interfaces:**
- `AgentState` adds `"break"` (a `break` wait), `"searching"` (inside a `pick` with `wrong_location`) and `"down"` (a vehicle between `down` and `up`). A `radio` wait reads as `"idle"`.
- `Timeline.absent(agent) -> boolean`. Absent agents are not drawn.
- `COLORS.state` gains `break` (grey), `searching` (orange) and `down` (dark red).

- [ ] **Step 1: Write the failing tests:**
  - `test("a break wait reads as break")`
  - `test("a wrong-location pick reads as searching")`
  - `test("a vehicle is down between down and up")`
  - `test("absent agents are hidden")`
  - `test("a 1.3.0 log still replays")`
  - An e2e check that the full-floor replay still shows its agents.
- [ ] **Steps 2–4: Fail, implement, pass:** `bun test`, `bun run typecheck`, `bunx playwright test`.
- [ ] **Step 5: Commit:** `feat(web): draw breaks, searches, down vehicles and absent people`

---

### Task 13: Spec and README

**Files:**
- Modify: `docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md` (§5.3, §5.4, §5.6, §5.8 1.4.0 note and measurements, §5.9, §7), `README.md` (Status, run parameters)

- [ ] **Step 1:** Write this plan's decisions into the spec as 5 Dec calls, with the 1.4.0 note and the Task 11 measurements.
- [ ] **Step 2:** Update the README's Status table and the `swarmshift run` examples (`--set`, `--overrides`).
- [ ] **Step 3: Commit:** `docs(spec): record the data-quality decisions`
