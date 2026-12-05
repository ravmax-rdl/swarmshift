# Full Floor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Put the rest of the warehouse on the floor. That means reach trucks and forklifts, and the five task classes beyond picking: replenish, putaway, unload, load and count. Outbound trucks with cut-offs come too (KPI 3), and so do Swarmshift's time separation, driver's check and back-out.

**Architecture:**
- The engine is split into a `World` (shared run state) and small process modules, so each class of work is one generator.
- Vehicles are their own agents in the log. A person collects one at the parking area and rides it, and the vehicle's moves and waits go out under its own id.
- Every new rule that differs by policy is a policy hook with a baseline default in `PolicyBase`. Everything else is floor physics, the same for every policy.

**Tech Stack:** Python 3.12, uv, SimPy, NumPy, SciPy, pydantic v2, pytest, ruff · bun, React, PixiJS v8, json-schema-to-typescript

**Spec:** `docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md`. Read §5.2 (floor, trucks, back-out), §5.3 (people, vehicles, task classes, cut-offs, inbound), §5.5 (time separation, driver's check), §5.6 (KPIs 1–3) and §5.8 (events, the 1.x rule) first. The Round 1 proposal ("05 Round 1 Proposal") binds what the prototype promises. Its §3.1 has the dispatcher offer work to "each idle worker or truck", and its §7 counts trucks in KPI 1.

**Branch:** `vehicles`, stacked on `policies` (PR #2). Its PR targets `main` and opens with "**Merge after #2.**"

**Owners:** Ravindu owns the simulation, with Claude. Gihan owns Task 15 (the viewer).

## Scope

**No cuts (decided 5 Dec).** The team builds the whole design, including the overflow placer, cycle counts and loading. The spec's cut flags are not needed, but each new class of work still sits behind its own scenario section (Task 5). That keeps the tiny scenario pick-only, so its golden log keeps checking the engine.

**In this plan:**
- floor areas: docks, staging lanes, the vehicle parking area, bulk reserve and overflow positions;
- reach trucks (two slots in a lane, slower inside aisles) and forklifts, collected and parked by licensed people;
- the five classes beyond pick: replenish (from face stock), putaway (reserve, then overflow), unload (inbound trucks), load (outbound pallets) and count (the blanket sweep);
- outbound departures and cut-offs (KPI 3), and vehicles in KPI 1;
- Swarmshift's time separation, driver's check and back-out, plus the deadline terms in Swarmshift's stimulus and Hungarian's cost;
- log schema 1.3.0, a `peak` scenario on the full floor, a tiny full-floor scenario with golden logs, and the viewer drawing all of it.

**In later plans (the order in which the PRs merge):**
1. **Data quality and the observed state (PR #4):**
   - missing scans and the 3-minute radio-in, plus reported breakdowns;
   - wrong recorded locations with the search penalty, record fixes by counts, and KPI 4;
   - duplicate scans and count mismatches, as ground truth for the anomaly detector;
   - absences, breaks, the temporary-staff slowdown and overrides.
2. **Demand, scenarios and Swarmshift's remaining rules (PR #5):**
   - UCI Online Retail II orders and the CBSL peak ratio (`swarmshift data fetch`), volume calibration, and the CSV import;
   - the six scenarios plus `faults`, and the 40-aisle layout;
   - the reserve pool, the fairness cap and the overflow placer (larder or scatter).
3. Grid runner and `summary.json` (Malindu). 4. Viewer: split screen, reason cards, KPI board and director mode (Gihan). 5. ML and Optuna, including a tuned hysteresis band on the gate (the proposal's "on/off hysteresis"), each kept only if a test shows a gain. 6. Results, the sensitivity table and the notebook. 7. README and run instructions (Lahiru).

## Decisions this plan makes (my call; Task 16 writes them into the spec)

1. **Floor areas.**
   - A staging row runs 4 m in front of the front cross-aisle, and the dock doors sit 8 m in front of it, one staging lane per dock.
   - Parking `PK` is at the east end of the staging row.
   - Bulk reserve is a column of locations one aisle pitch east of the floor. Each location holds a few pallet positions.
   - Overflow positions are spare top-level spaces at evenly spaced bays in each aisle, so overflow placed in the forward area brings trucks into the pick aisles, which is what the placer will weigh.
2. **Vehicles are agents.**
   - A person walks to `PK`, takes the lowest-id free vehicle of the kind the task needs, and rides it. The person keeps it while their next task needs the same kind, and otherwise drives back and parks.
   - The engine reserves a vehicle for the person at assignment. A person who finds none (all taken, or later broken down) waits with reason `vehicle`, which is not blocked time.
   - The person's dot is hidden in the replay between the `taken` and `parked` vehicle events.
3. **A reach truck holds two adjacent slots** inside a lane, and moves at 1.0 m/s there and 2.0 m/s in the open (spec §5.2). Anyone waiting for a slot that a vehicle holds waits with reason `truck`.
4. **Stock.**
   - Each forward face holds up to 40 units, and a replenishment is raised when it falls to 5 or fewer. Initial stock is uniform in 6..40 from its own stream.
   - A pick line takes 1 to 3 units, drawn when the order is generated.
   - A replenishment brings one pallet, fills the face to capacity, and frees the pallet's position. All of these are assumptions until PR #5 brings real quantities.
5. **Where a replenishment pallet comes from.** It comes from the SKU's nearest tracked pallet, in overflow or reserve. If there isn't one, it comes from the SKU's home reserve location, which stands for stock already in reserve at shift start.
6. **Putaway goes to reserve while it has a free position (all policies), and otherwise to overflow.** Where in overflow is a policy hook. Its baseline is the nearest free overflow position to the staging lane, and Swarmshift's larder-or-scatter replaces it in PR #5. With no space left, the pallet stays at staging and the task is cancelled with a reason.
7. **Outbound.**
   - Docks D1–D3 are outbound and D4–D6 inbound.
   - Each order gets a dock from its own stream, and a departure by its creation time (08:30 → 10:00 truck, 12:00 → 13:30 truck, later → none).
   - A finished pick list is dropped at its dock's staging lane, onto that departure's open outbound pallet. The pallet closes at 8 orders, or 30 minutes before departure. An order staged after that closes its own pallet.
   - Each closed pallet is one load task. An order is on time if its pallet is loaded before its truck departs.
   - At departure, the unassigned load tasks for that truck are cancelled, and their orders are late.
8. **The pick list starts where the picker is.** The list arrives on the handheld, and the trolley return isn't modelled. On a floor without docks, pickers still walk back to the depot, so the tiny golden log keeps its meaning.
9. **Inbound.** A truck arrives every 60 minutes from 06:30 to 12:30 at D4–D6 in turn, with 18 pallets. Each pallet's SKU is drawn uniformly from its own stream until PR #5 weights it by demand. Each pallet is one unload task: 60 s at the dock, then to staging, where it becomes a putaway task.
10. **Counts.**
    - The blanket sweep walks every face in floor order, in count lists of 8 locations that never span two aisles.
    - Two lists wait at any time, and a new one is released when one is assigned. Each location takes 90 s, at its slot in the lane.
    - FIFO's two count-role people do the sweep. Other policies give it to anyone with a count licence.
11. **Time separation, driver's check and back-out are Swarmshift-only** (spec §5.5, §5.2).
    - Gate priority is `backout` > `truck` > `closed` > `open`.
    - A truck gate holds pickers with no T_hold limit, because safety wins.
    - The truck shows at its gate from the moment it waits at the entry, so the aisle drains and the truck can't starve.
    - Back-out after T = 90 s (an untuned default, `t_backout_s`). Whether the slots behind are empty is re-checked every 5 s.
12. **Deadlines.**
    - Picks and loads carry their departure as a due time.
    - Swarmshift's urgency for a class is the sum, over its waiting tasks with a due time, of `max(0, 1 − slack_min / 30)`, where slack is the time to the due time less the standard task time. The default `c` becomes 1.0.
    - Hungarian's late term is `max(0, now + travel + task − due)` in minutes.

## Global Constraints

- **Tooling:** Python `>=3.12,<3.13` on uv, and bun for web work.
- **Determinism:**
  - The same spec gives byte-identical logs, and no decision iterates over an unordered set.
  - New randomness gets new named streams, appended to `STREAM_NAMES`, so existing streams don't move: `stock`, `quantities`, `routes` and `inbound`.
- **Policy isolation:** nothing under `src/swarmshift/policies/` imports `swarmshift.sim` or `swarmshift.kpi`. Policies decide from `ObservedState` only.
- **Fair baselines:** every policy sees the same `ObservedState`, uses the same `Estimator`, and runs on the same floor physics. Only Swarmshift separates trucks from pickers (spec decision 12).
- **KPI 2:** waits with reason `slot`, `entry`, `truck` or `gate` count as blocked, for vehicles too. `vehicle` and `assignment` waits do not.
- **KPI 1:** people and vehicles are counted separately, and `idle_while_queued_ms` is their total.
- **Log versions:**
  - 1.x additions are nullable with default `None`. This plan sets `1.3.0`.
  - Regenerate `web/src/log/schema.json` and `types.ts` with every model change.
- **Golden logs:** regenerate on purpose only, with the reason in the commit body. Task 1 must leave `tiny-fifo-0` byte-identical.
- **Text:**
  - Reason lines use ` · `, and no language model is used in any decision.
  - Worker IDs are synthetic (W01…), and vehicles are RT1… (reach trucks) and FL1… (forklifts).
- **Speed:** one full `peak` shift runs in under 20 s on a laptop (spec §5.9).
- **Commits:** small, written as `type(scope): description`, with no attribution trailers.

## Review Focus

1. **A full floor never deadlocks.** Trucks wait for pickers to drain, pickers wait behind trucks, someone backs out, and every gate is closed. Every movement still ends within the shift, and tasks keep finishing. Task 14 checks it: under each policy, the `peak` run finishes a task in every hour.
2. **A class has no vehicles, or nobody holds its licence** (for example a scenario with no forklifts). No policy assigns that work. It waits, it counts toward KPI 1 only for people licensed for it, and nothing crashes. Task 4 (`can_take`) and Task 7 cover it.
3. **Reserve and overflow are both full.** The pallet stays at staging, and the putaway is cancelled with the reason `no free space`. Task 9 covers it.
4. **Scenario inputs that don't fit the floor:** a dock not in the layout, a departure before its own order cut-off, or inbound docks that overlap outbound docks. Loading fails with a message that names the field. Task 5 covers it.
5. **A rider at shift end, or a vehicle reserved but not yet taken.** The log closes cleanly, with the vehicle's last move and wait events, and every agent ends somewhere real. Task 7 covers it.

---

### Task 1: Split the engine into a World and process modules (no behaviour change)

**Files:**
- Create: `src/swarmshift/sim/world.py`, `src/swarmshift/sim/people.py`, `src/swarmshift/sim/jobs.py`, `src/swarmshift/sim/flows.py`
- Modify: `src/swarmshift/sim/engine.py` (keeps `RunSpec`, `RunResult`, `params_hash`, `_log_layout` and `run`)

**Interfaces:**
- Produces: `class World` in `sim/world.py`, which owns the run state the closures share today.
  - **Attributes:**
    - the run's tools: `env`, `layout`, `assumptions`, `streams`, `writer`, `kpi`, `policy`, `lanes`;
    - task state: `tasks: dict[str, Task]`, `views: dict[str, TaskView]`, `assigned: set[str]`;
    - aisle state: `occupancy: dict[str, int]`, `gate_state: dict[str, GateState]`.
  - **Methods:**
    - `observed_state() -> ObservedState`
    - `wake() -> None`
    - `check(aisle: str, delta: int) -> None`
    - `floor_changed() -> simpy.Event`, the event that fires at the next occupancy or gate change
    - `show(task_id: str, tick_s: float) -> None`, which builds the `TaskView` and emits `task_visible`
  - **Processes:**
    - `sim/people.py`: `worker(world, person, mover) -> SimGen`
    - `sim/jobs.py`: `do_pick_task(world, person, mover, task) -> SimGen`
    - `sim/flows.py`: `arrivals(world)`, `exports(world)`, `kpi_ticks(world)`

- [ ] **Step 1: Move the code.** Keep every emit, wake and `kpi` call in the same order, so the log is byte-identical.
- [ ] **Step 2: Verify:** `uv run pytest` passes, and `tests/test_golden.py` passes unchanged.
- [ ] **Step 3: Commit:** `refactor(sim): split the engine into a world and process modules`

---

### Task 2: Log schema 1.3.0

**Files:**
- Modify: `src/swarmshift/log/models.py`, `tests/log/test_models.py`
- Regenerate: `web/src/log/schema.json`, `web/src/log/types.ts`, `tests/golden/tiny-fifo-0.json.gz`

**Interfaces:**
- **Produces, in `swarmshift.log.models`:**
  - `SCHEMA_VERSION = "1.3.0"`
  - `TaskClass = Literal["pick", "replenish", "putaway", "unload", "load", "count"]`
  - `WaitReason` gains `"vehicle"`, and `GateState` gains `"truck"` and `"backout"`.
  - `LayoutNode.kind` gains `"dock"`, `"staging"`, `"parking"` and `"reserve"`.
  - `LogLayout.overflow: list[str] | None = None` lists the slot ids with an overflow position.
  - `AgentInfo.kind: Literal["picker", "reach_truck", "forklift"]`. Here `"picker"` means any person, for 1.x compatibility.
  - `TaskCreatedEvent.cls: TaskClass`, plus `node: str | None = None` (where the task starts), `sku: str | None = None`, `due: int | None = None` (ms) and `dock: str | None = None`.
- **New events, all in the `Event` union:**
  - `HandleEvent(type="handle", t, t1, agent, task, node, action: Literal["lift", "lower", "count", "load", "unload"])`
  - `VehicleEvent(type="vehicle", t, vehicle, state: Literal["taken", "parked", "up", "down", "reported_down"], driver: str | None = None)`
  - `SafetyCheckEvent(type="safety_check", t, aisle, truck, unseen: list[str])`
  - `TruckArriveEvent(type="truck_arrive", t, dock, pallets: int)`
  - `TruckDepartEvent(type="truck_depart", t, dock, orders_on_time: int, orders_late: int)`
  - `TaskCancelledEvent(type="task_cancelled", t, task, reason: str)`
- **New nullable counters:**
  - `KpiEvent` and `RunSummary` gain `idle_people_ms`, `idle_vehicles_ms`, `orders_on_time` and `orders_late`.
  - `RunSummary` also gains `orders_due`.

- [ ] **Step 1: Write the failing tests:**
  - `test_new_events_parse_from_the_union`: one dict per new type validates through `TypeAdapter(Event)`.
  - `test_a_1_2_log_still_loads`: the committed `tiny-fifo-0` log from before this task validates.
  - `test_schema_version`: `SCHEMA_VERSION == "1.3.0"`.
- [ ] **Step 2: Run them:** `uv run pytest tests/log/test_models.py -v` fails with an `ImportError`.
- [ ] **Step 3: Add the models.** Each new field gets a comment saying "added in 1.3.0".
- [ ] **Step 4: Regenerate the schema, the types and the golden log.** Then check that the old and new golden logs are equal once null fields and `schema_version` are dropped, using a short Python one-liner over both files.
- [ ] **Step 5: Commit:** `feat(log): add vehicles, handling, trucks and cut-off counts (schema 1.3.0)`, with a body saying the golden log changes only in its version and new null fields.

---

### Task 3: Floor areas: docks, staging, parking, reserve and overflow

**Files:**
- Modify: `src/swarmshift/floor/layout.py`, `data/layouts/scenario-warehouse.yaml`, `src/swarmshift/sim/engine.py` (`_log_layout`), `tests/floor/test_layout.py`
- Create: `data/layouts/tiny-docks.yaml`

**Interfaces:**
- **`LayoutSpec` gains optional fields:** `docks: int = 0`, `reserve_locations: int = 0`, `reserve_positions: int = 0`, `overflow_per_aisle: int = 0`.
- **`Layout` gains:**
  - `docks: list[str]`, with ids `D1…`;
  - `staging: dict[str, str]`, mapping each dock to its staging node `ST1…`;
  - `parking: str | None`, which is `"PK"` when there are docks;
  - `reserve: list[str]` with ids `RS01…`, and `reserve_positions: int`;
  - `overflow: list[str]`, the slot ids.
- **Geometry:**
  - Staging nodes sit at y = −4, below the front of evenly spaced aisles, and docks sit at y = −8 below them.
  - `PK` is at (aisles × pitch, −4).
  - Reserve locations are spread evenly over y in (0, back_y) at x = (aisles + 1) × pitch.
- **Open-graph edges:**
  - the staging row as a chain, and each `STk` to its `Dk` and to the nearest aisle-front node;
  - `PK` to the last staging node and to `E.f`;
  - the reserve as a chain from `R.f` (at y = 0) to `R.b` (at y = back_y), with `R.f`–`E.f` and `R.b`–`E.b`.
- **Overflow slots:** in each aisle, `overflow_per_aisle` slots at evenly spaced bay positions, round((i + 1) × bays / (n + 1)) − 1.
- **Data:**
  - `scenario-warehouse.yaml` gains docks 6, reserve_locations 40, reserve_positions 4 and overflow_per_aisle 4.
  - `tiny-docks.yaml`: 2 aisles, 5 bays, 1 level, 2 docks, 2 reserve locations of 2 positions, and 1 overflow slot per aisle.

- [ ] **Step 1: Write the failing tests:**
  - `test_tiny_layout_has_no_dock_areas`: node ids are exactly today's set.
  - `test_docks_staging_and_parking_are_on_the_open_graph`: on the 20-aisle floor, `shortest_open_path("D1", "PK")`, `("ST3", "A05.f")` and `("D6", "RS40")` exist, and none goes through a slot node.
  - `test_overflow_slots_are_evenly_spaced`: 80 slots, 4 in each aisle, at bays 5, 10, 15 and 20.
  - `test_log_layout_lists_overflow_slots`
- [ ] **Step 2: Run them; they fail. Step 3: Implement. Step 4: `uv run pytest` passes,** and the tiny golden log is unchanged.
- [ ] **Step 5: Commit:** `feat(floor): add docks, staging, parking, bulk reserve and overflow positions`

---

### Task 4: Task classes, licences and what policies see

**Files:**
- Modify:
  - `src/swarmshift/observe/state.py`, `src/swarmshift/policies/base.py`, `src/swarmshift/policies/estimate.py`;
  - `src/swarmshift/policies/fifo.py`, `src/swarmshift/policies/greedy.py`, `src/swarmshift/policies/hungarian.py`, `src/swarmshift/policies/swarmshift/dispatcher.py`;
  - `tests/support.py` and `tests/policies/*`.

**Interfaces:**
- **`observe/state.py`:**
  - `TASK_LICENCE = {"pick": "pick", "count": "count", "replenish": "reach", "putaway": "reach", "unload": "forklift", "load": "forklift"}`
  - `TASK_VEHICLE = {"replenish": "reach_truck", "putaway": "reach_truck", "unload": "forklift", "load": "forklift"}`
  - `TaskView` gains `start: str = ""` (pick and count: the first aisle's entry), `end: str = ""`, `due_ms: int | None = None` and `vehicle: str | None = None`.
  - `PersonView` gains `riding: str | None = None` (a vehicle kind) and `def can_do(self, cls: str) -> bool`.
  - `ObservedState` gains:
    - `vehicles_free: Mapping[str, int]`, by kind;
    - `trucks: Mapping[str, int]`, the trucks waiting at or inside each aisle;
    - `backout: frozenset[str]`;
    - `free_reserve: int = 0` and `free_overflow: tuple[str, ...] = ()`.
- **`policies/base.py`:**
  - `ROLE_CLASSES` adds `"reach": {"replenish", "putaway"}` and `"forklift": {"unload", "load"}`.
  - `def can_take(state: ObservedState, person: PersonView, task: TaskView) -> bool`: licensed, and either the task needs no vehicle, or the person rides that kind, or one is free.
- **Estimator:**
  - `Estimator.from_assumptions(layout, assumptions)`. The old constructor stays, with keyword defaults for the vehicle speeds and handling times.
  - `travel_s(a, b, speed_mps=None)`.
  - `task_s(task)` by class, with the end at `task.end`, or the depot when it is empty. That keeps the tiny estimates unchanged.
- **Policies:**
  - FIFO, greedy, Hungarian and the dispatcher filter with `can_take`.
  - Greedy and Hungarian measure travel to `task.start`, at the task's vehicle speed when it needs one and at walking speed otherwise.

- [ ] **Step 1: Write the failing tests:**
  - `test_fifo_reach_role_takes_oldest_replenish_not_pick`
  - `test_greedy_takes_nearest_task_across_classes`
  - `test_can_take_needs_a_free_vehicle_unless_riding_one`
  - `test_hungarian_never_assigns_vehicle_work_with_no_vehicle_free`
  - `test_dispatcher_offers_only_classes_it_can_take`
  - `test_estimator_replenish_standard_time`, on `tiny-docks`, against a hand-computed value with travel at 2.0/1.0 m/s and 2 × 40 s of handling
- [ ] **Steps 2–4: Fail, implement, pass;** the golden log is unchanged.
- [ ] **Step 5: Commit:** `feat(policies): see every task class, licence and free vehicle`

---

### Task 5: Inputs: assumptions and scenario sections for the new work

**Files:**
- Modify: `data/assumptions.yaml`, `src/swarmshift/assumptions.py`, `src/swarmshift/sim/scenario.py`, `src/swarmshift/sim/rng.py`, `tests/test_assumptions.py`
- Create: `tests/sim/test_scenario.py`

**Interfaces:**
- **New assumptions, each with a source label:**
  - reach truck: `reach_speed_open_mps 2.0`, `reach_speed_aisle_mps 1.0`, `reach_handle_s 40`;
  - forklift: `forklift_speed_mps 2.5`, `forklift_handle_s 60`;
  - counts: `count_time_s 90`, `count_list_locations 8`, `count_sweep_window 2`;
  - outbound: `outbound_pallet_orders 8`, `outbound_close_lead_s 1800`;
  - backing out: `backout_recheck_s 5`.
- **New scenario sections, all optional (`None` means that work is off):**
  - `vehicles: {reach_truck: int, forklift: int}`
  - `replenish: {face_capacity_units: int, replenish_at_units: int}`
  - `inbound: {first: "HH:MM", every_min: int, last: "HH:MM", pallets: int, docks: list[str], reserve_free: int}`. `reserve_free` is the number of free reserve positions at shift start: 60 on `peak`, an assumption.
  - `outbound: {docks: list[str], departures: list[{depart: "HH:MM", orders_until: "HH:MM"}]}`
  - `counts: {sweep: bool}`
- **`ScenarioSpec`** gains `def at_s(self, hhmm: str) -> int`, the seconds since shift start.
- **`PersonSpec.role`** must be one of `pick`, `count`, `reach` or `forklift`, and must be one of the person's licences.
- **`STREAM_NAMES`** appends `stock`, `quantities`, `routes` and `inbound`.

- [ ] **Step 1: Write the failing tests:**
  - `test_tiny_scenario_has_no_new_work`
  - `test_departure_must_follow_its_cutoff`
  - `test_dock_must_exist_in_the_layout`: the message names the dock and the layout.
  - `test_inbound_and_outbound_docks_must_not_overlap`
  - `test_role_must_be_held_as_a_licence`
  - `test_new_streams_leave_the_old_ones_unchanged`: the first `arrivals` draw for seed 0 equals the value before the change.
- [ ] **Steps 2–4: Fail, implement, pass.** The golden log changes only in its header `assumptions`. Regenerate it, and say so in the commit body.
- [ ] **Step 5: Commit:** `feat(sim): add the inputs for vehicles, stock, inbound, outbound and counts`

---

### Task 6: Vehicles in lanes, trucks blocking pickers, and back-out movement

**Files:**
- Modify: `src/swarmshift/sim/motion.py`, `tests/sim/test_motion.py`

**Interfaces:**
- `Mover(..., *, aisle_speed_mps: float | None = None, length_slots: int = 1, kind: str = "picker")`. A two-slot mover requests slot k+1 before releasing slot k−1.
- `Lanes.holder(slot) -> str | None` returns the kind holding a slot. A mover waiting on a slot held by a vehicle opens its wait with reason `truck`.
- `Mover.traverse(..., backout_after_s: float | None = None, recheck_s: float = 5.0, on_backout: Callable[[bool], None] | None = None) -> list[str]` returns the stop slots not yet visited. The list is empty after a full pass.
- **The back-out itself:**
  - It fires when the mover has been blocked inside the lane (not at slot 0's entry wait) for `backout_after_s`, and every slot behind it is free.
  - The mover then walks the slots back to the entry, calls `on_backout(True)` before and `on_backout(False)` after, and returns the unvisited stops.
  - If a slot behind is taken, it re-checks every `recheck_s` while still waiting for the slot ahead.

- [ ] **Step 1: Write the failing tests:**
  - `test_truck_holds_two_adjacent_slots`
  - `test_picker_behind_a_truck_waits_with_reason_truck`
  - `test_truck_is_slower_inside_an_aisle`: the move timing is 1.0 m/s in the lane and 2.0 m/s outside.
  - `test_blocked_picker_backs_out_after_t_with_empty_slots_behind`: it returns the unvisited stops, ends at the entry, and its path goes back through the slots.
  - `test_no_back_out_while_someone_waits_behind`
- [ ] **Steps 2–4: Fail, implement, pass;** the golden log is unchanged.
- [ ] **Step 5: Commit:** `feat(sim): let vehicles hold two slots and pickers back out of a blocked aisle`

---

### Task 7: The vehicle pool, riding, and vehicles in KPI 1

**Files:**
- Create: `src/swarmshift/sim/vehicles.py`, `tests/sim/test_vehicles.py`
- Modify: `src/swarmshift/kpi/counters.py`, `tests/kpi/test_counters.py`, `src/swarmshift/sim/world.py`, `src/swarmshift/sim/people.py`, `src/swarmshift/sim/engine.py` (vehicle agents in the header, start node `PK`)

**Interfaces:**
- `Vehicle(id: str, kind: str, mover: Mover)`
- `VehiclePool(vehicles: list[Vehicle], parking: str)`, with these methods:
  - `reserve(kind: str) -> Vehicle | None`: the lowest-id parked, unreserved vehicle that is up;
  - `release(vehicle)`;
  - `free_count(kind) -> int`;
  - `take(vehicle, driver: str, now_s)`, which emits `vehicle taken`;
  - `park(vehicle, now_s)`, which emits `vehicle parked`.
- `KpiCounters(people: dict[str, frozenset[str]], vehicles: dict[str, str] | None = None)` (vehicle id → kind):
  - `set_vehicle_free(now_s, vehicle_id, free)`;
  - person idle means free while any waiting class with `TASK_LICENCE[cls]` in their licences has tasks;
  - vehicle idle means free while any waiting class with `TASK_VEHICLE[cls] == kind` has tasks;
  - the snapshot and the summary fill `idle_people_ms` and `idle_vehicles_ms`.
- **`worker` loop:**
  1. On an assignment that needs a vehicle the person isn't riding, it reserves one, then walks to `PK`. If none was reserved, it waits with reason `vehicle` until `pool` frees one.
  2. It takes the vehicle, and the task runs on the vehicle's mover.
  3. When the next choice needs no vehicle, or another kind, the person drives back and parks first. With no choice, the person parks and then waits.

- [ ] **Step 1: Write the failing tests:**
  - `test_vehicle_idle_counts_while_parked_and_its_work_waits`
  - `test_people_idle_uses_licence_classes`
  - `test_idle_total_is_people_plus_vehicles`
  - `test_reserve_gives_lowest_free_id_and_skips_reserved`
  - `test_rider_at_shift_end_closes_cleanly`, an engine test on a 1-hour tiny-docks scenario. The last vehicle event is `taken` or `parked`, and every move ends at a layout node.
- [ ] **Steps 2–4: Fail, implement, pass;** the golden log is unchanged.
- [ ] **Step 5: Commit:** `feat(sim): add the vehicle pool, riding drivers and vehicles in KPI 1`

---

### Task 8: Stock and replenishment

**Files:**
- Create: `src/swarmshift/sim/stock.py`, `tests/sim/test_stock.py`
- Modify: `src/swarmshift/sim/work.py` (`PickLine.units`, `ReplenishTask`), `src/swarmshift/sim/jobs.py`, `src/swarmshift/sim/world.py`

**Interfaces:**
- **`Storage(layout, reserve_free_at_start: int)`:**
  - `free_reserve() -> int`
  - `nearest_free_reserve(origin: str) -> str`
  - `put(location: str, sku: str) -> None`
  - `source_for(sku: str, near: str) -> str`: a reserve location or an overflow slot
  - `take(location: str, sku: str) -> None`
  - `free_overflow() -> tuple[str, ...]`
- **`Stock(skus, capacity, reorder_at, rng)`:**
  - `pick(sku, units) -> bool`, true when a replenishment is now due
  - `refill(sku)`
  - `units(sku)`
- **The task:** `ReplenishTask(id "RP0001…", created_s, sku, face_slot, aisle, source)`.
  - Its job takes the source: the reserve location (40 s lift), or a traverse of the overflow aisle stopping at its slot.
  - Then it traverses the face's aisle, stopping at the face slot (40 s lower), and refills the face.
  - Each lift and lower emits a `handle` event.
- **The trigger:** one open replenishment per SKU at most. It is raised in `do_pick_task` after the pick line that crosses the reorder level.

- [ ] **Step 1: Write the failing tests:**
  - `test_crossing_the_reorder_level_raises_one_replenishment`
  - `test_refill_restores_capacity_and_allows_the_next`
  - `test_source_prefers_the_nearest_tracked_pallet`
  - `test_home_reserve_location_is_deterministic`
  - `test_replenishment_runs_end_to_end`, an engine test on tiny-docks: the face is refilled, and the truck's moves pass through the face's lane.
- [ ] **Steps 2–4: Fail, implement, pass. Step 5: Commit:** `feat(sim): track face stock and raise replenishments`

---

### Task 9: Inbound trucks, unload and putaway

**Files:**
- Modify: `src/swarmshift/sim/flows.py` (`inbound(world)`), `src/swarmshift/sim/work.py` (`UnloadTask`, `PutawayTask`), `src/swarmshift/sim/jobs.py`, `src/swarmshift/policies/base.py` (`place_overflow`)
- Create: `tests/sim/test_inbound.py`

**Interfaces:**
- **Inbound trucks:**
  - A truck at `first + k × every_min` (up to `last`) docks at `docks[k % len]`, and emits `truck_arrive`.
  - It brings `pallets` unload tasks (`UL0001…`, each with a pallet id `IP0001…`), whose SKU comes from the `inbound` stream.
- **An unload job:** the forklift goes to the dock, 60 s `unload`, then to staging. At the end it creates `PutawayTask` (`PA0001…`) there.
- **A putaway job:**
  1. Lift for 40 s at staging.
  2. Choose a destination at the lift: `nearest_free_reserve(staging)` if `free_reserve() > 0`; otherwise `policy.place_overflow(state, sku, staging)`; otherwise cancel with the reason `no free space`.
  3. Travel to the destination (an overflow slot is a lane traverse), then lower for 40 s.
- **`PolicyBase.place_overflow(state: ObservedState, sku: str, origin: str) -> str | None`:** the nearest of `state.free_overflow` by `estimator.travel_s(origin, entry)`, with ties broken by slot id.

- [ ] **Step 1: Write the failing tests:**
  - `test_each_truck_creates_its_pallets_as_unload_tasks`
  - `test_unloaded_pallet_becomes_a_putaway_at_its_staging_lane`
  - `test_putaway_fills_reserve_before_overflow`
  - `test_baseline_overflow_is_the_nearest_free_slot`
  - `test_no_space_cancels_the_putaway`
- [ ] **Steps 2–4: Fail, implement, pass. Step 5: Commit:** `feat(sim): unload inbound trucks and put pallets away`

---

### Task 10: Outbound pallets, loading and cut-offs (KPI 3)

**Files:**
- Create: `src/swarmshift/sim/outbound.py`, `tests/sim/test_outbound.py`
- Modify: `src/swarmshift/sim/work.py` (`PickTask.dock`, `PickTask.due_s`, `LoadTask`), `src/swarmshift/sim/jobs.py`, `src/swarmshift/sim/flows.py` (departures), `src/swarmshift/kpi/counters.py`

**Interfaces:**
- `departure_for(created_s: float, departures: list[tuple[int, int]]) -> int | None`: the first departure whose `orders_until` is later than `created_s`.
- **`Outbound(departures, pallet_orders, close_lead_s)`:**
  - `stage(order_id, dock, depart_s, now_s) -> LoadTask | None`
  - `close_due(now_s) -> list[LoadTask]`
  - `loaded(task, now_s)`
  - `depart(dock, depart_s) -> tuple[int, int]` (on time, late)
- **The task:** `LoadTask(id "LD0001…", dock, depart_s, orders: tuple[str, ...])`. Its due time is the departure.
- **A pick list's end:**
  - The picker walks to the order's staging lane, and the order is staged.
  - An order with no departure is staged and never loaded.
- **Departures:**
  - Each emits `truck_depart` per outbound dock, and cancels that truck's unassigned load tasks with the reason `truck departed`.
- **KPI 3:**
  - `KpiCounters.orders(on_time, late)`; the summary fills `orders_due`, `orders_on_time` and `orders_late`.

- [ ] **Step 1: Write the failing tests:**
  - `test_order_takes_the_first_truck_whose_cutoff_is_later`: 08:29:59 goes on the 10:00 truck, 08:30 on the 13:30 truck, and 12:00 on none.
  - `test_pallet_closes_at_eight_orders`
  - `test_partial_pallets_close_thirty_minutes_before_departure`
  - `test_order_is_on_time_only_if_loaded_before_departure`
  - `test_departure_cancels_unassigned_loads`
- [ ] **Steps 2–4: Fail, implement, pass. Step 5: Commit:** `feat(sim): stage orders, load outbound pallets and measure cut-offs`

---

### Task 11: The cycle-count sweep

**Files:**
- Modify: `src/swarmshift/sim/work.py` (`CountTask`, `sweep_lists`), `src/swarmshift/sim/flows.py`, `src/swarmshift/sim/jobs.py`
- Create: `tests/sim/test_counts.py`

**Interfaces:**
- `sweep_lists(layout, per_list: int) -> Iterator[tuple[str, tuple[str, ...]]]` yields (aisle, faces) in floor order and wraps around at the end.
- **The task:** `CountTask(id "CC0001…", aisle, faces)`.
- **The job:** a lane traverse that stops at each face's slot for `count_time_s` per face, with one `handle count` event per face.
- **Release:** `count_sweep_window` lists are released at shift start, and another each time one is assigned.

- [ ] **Step 1: Write the failing tests:**
  - `test_sweep_lists_never_span_two_aisles`
  - `test_sweep_wraps_around`
  - `test_window_keeps_two_lists_waiting`
  - `test_count_stop_takes_ninety_seconds_per_location`
- [ ] **Steps 2–4: Fail, implement, pass. Step 5: Commit:** `feat(sim): run the blanket cycle-count sweep`

---

### Task 12: Swarmshift's time separation, driver's check and back-out

**Files:**
- Modify:
  - `src/swarmshift/policies/swarmshift/aisles.py`, `src/swarmshift/policies/swarmshift/__init__.py`, `src/swarmshift/policies/swarmshift/params.py`;
  - `src/swarmshift/policies/base.py`, `src/swarmshift/sim/jobs.py`, `src/swarmshift/sim/world.py`;
  - `tests/policies/test_aisles.py`.
- Create: `tests/sim/test_separation.py`

**Interfaces:**
- **`PolicyBase` additions:**
  - `separates_trucks: bool = False`
  - `backout_after_s: float | None = None`
  - `admit_truck(state, aisle, held_ms) -> int`, which returns 0
- **`SwarmshiftParams` adds** `t_backout_s: float = Field(90.0, ge=0)`.
- **`AisleController.gate`** goes through `backout`, then `truck` (`state.trucks[aisle] > 0`), then `closed`, then `open`.
  - `admit` holds pickers at `truck` and `backout` gates. It re-checks on every floor change, with no T_hold limit.
  - `admit_truck` holds while observed pickers are in the aisle or a back-out runs.
- **The engine:**
  - It counts a truck in `world.trucks` from its arrival at the entry until it exits, and logs gate changes.
  - With `separates_trucks`, the driver's check runs after admission. If the true occupants include anyone, it emits `safety_check` with `unseen` (true minus observed) and waits for the aisle to be truly empty.
  - The world tracks true and observed occupant ids per aisle, and they are equal until PR #4 drops scans.
- **Back-out:**
  - The engine passes `policy.backout_after_s` to picker traverses.
  - `on_backout` adds the aisle to or removes it from `world.backout` and logs the gate.
  - The unvisited stops go to the end of the picker's list.

- [ ] **Step 1: Write the failing tests:**
  - `test_gate_priority_backout_truck_closed_open`
  - `test_truck_gate_holds_pickers_without_t_hold`
  - `test_admit_truck_waits_for_observed_pickers`
  - `test_trucks_and_pickers_never_share_an_aisle_under_swarmshift`: an engine test on tiny-full that checks the in-aisle intervals from the moves.
  - `test_baselines_do_share_aisles`: the same scenario under FIFO has at least one overlap.
  - `test_driver_check_catches_an_unseen_picker`: an engine-level unit with an observed occupant set forced empty.
  - `test_back_out_moves_owed_lines_to_the_end`
- [ ] **Steps 2–4: Fail, implement, pass. Step 5: Commit:** `feat(policies): separate trucks from pickers, check the aisle and back out`

---

### Task 13: Due times in the dispatcher and Hungarian

**Files:**
- Modify: `src/swarmshift/policies/swarmshift/dispatcher.py`, `src/swarmshift/policies/swarmshift/params.py` (`c` default 1.0), `src/swarmshift/policies/hungarian.py`, `tests/policies/test_dispatcher.py`, `tests/policies/test_hungarian.py`

**Interfaces:**
- `Dispatcher.urgency(state, tasks) -> float = Σ max(0, 1 − slack_min / 30)`, where `slack_min = (due_ms − now_ms) / 60000 − task_s / 60`. Tasks without a due time add 0. The reason line gains `· N due soon` when the urgency is above 0.
- **Hungarian:** `late_min = max(0, now + travel + task_s − due) / 60` for each pair.

- [ ] **Step 1: Write the failing tests:**
  - `test_urgency_rises_as_the_due_time_nears`
  - `test_tasks_without_due_times_add_no_urgency`
  - `test_hungarian_prefers_the_task_that_would_be_late`
- [ ] **Steps 2–4: Fail, implement, pass. Step 5: Commit:** `feat(policies): weigh due times in the dispatcher and Hungarian`

---

### Task 14: Scenarios, golden logs and the full-floor probe

**Files:**
- Create:
  - `data/scenarios/tiny-full.yaml`: tiny-docks, 1 hour, 3 pickers (W03 in the count role), 1 reach driver, 1 forklift driver, 1 reach truck, 1 forklift, a faster stock turnover (capacity 4, reorder at 1), inbound at 06:10 with 3 pallets, one departure at 06:45 with cut-off 06:30, and counts on;
  - `data/scenarios/peak.yaml`: peak staffing as in spec §5.3, with W17 and W18 in the count role, W25–W30 reach (W25 and W26 also pick), and W31–W34 forklift (W31 also reach). It has 6 reach trucks, 4 forklifts, and inbound and outbound as in the decisions above. The volume is a placeholder of 900 lines/h, labelled "calibrated in PR #5";
  - `tests/golden/tiny-full-fifo-0.json.gz` and `tests/golden/tiny-full-swarmshift-0.json.gz`;
  - `tests/sim/test_full_floor.py`.
- Modify: `tests/test_golden.py` (it becomes parametrized over the three goldens)

- [ ] **Step 1: Write the tests:**
  - `test_every_task_ends_done_cancelled_or_open`
  - `test_runs_are_byte_identical` (tiny-full × 4 policies)
  - `test_peak_finishes_work_every_hour` (one run per policy, marked `slow`)
  - `test_peak_runs_under_twenty_seconds`
- [ ] **Step 2: Generate the goldens, and run the suite.**
- [ ] **Step 3: Measure** `peak` for each policy: wall time, log size, tasks done by class, idle people and vehicles, blocked time, and the KPI 3 share. Put the numbers in the PR body.
- [ ] **Step 4: Commit:** `feat(sim): add the peak and tiny full-floor scenarios with golden logs`

---

### Task 15: Viewer: docks, vehicles, riders and gate colours

**Owner:** Gihan

**Files:**
- Modify: `web/src/replay/timeline.ts`, `web/src/floor/draw.ts`, `web/src/floor/FloorView.tsx`, `web/tests/timeline.test.ts`, `web/tests/draw.test.ts`
- Create: `web/e2e-runs/tiny-full-swarmshift-0.json.gz` (a copy of the golden log)

**Interfaces:**
- `Timeline.kindOf(agent) -> "picker" | "reach_truck" | "forklift"`
- `Timeline.ridingAt(person, tMs) -> string | null` (the vehicle id), from `vehicle` events.
- `AgentState` gains `handling`, from `handle` events.
- **Gate colours:** open green, closed red, `truck` amber `0xf5a623`, `backout` blue `0x8ab4ff`.
- **Drawing:**
  - Docks are drawn as wall notches, staging as pads, parking as a bay, and reserve locations as rack blocks.
  - Vehicles are rectangles oriented along their leg.
  - A riding person isn't drawn.

- [ ] **Step 1: Write the failing tests:**
  - `riding person is hidden between taken and parked`
  - `vehicles are listed with their kind`
  - `gate colours cover truck and backout`
  - `a 1.2.0 log still replays`
- [ ] **Steps 2–4:** `bun test tests` fails, then implement and pass. Then run `bun run typecheck`, and `bun run e2e` passes.
- [ ] **Step 5: Commit:** `feat(web): draw docks, reserve, vehicles and truck gates`

---

### Task 16: Spec, README and status

**Files:**
- Modify: `docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md` (§5.2, §5.3, §5.5, §5.8 1.3.0, and §7, with this plan's decisions marked "(my call, 5 Dec)"), `README.md` (Status table, the line under Fig 5)

- [ ] **Step 1: Write the decisions and the new status.** "No cuts" replaces the cut order in §3.
- [ ] **Step 2:** `uv run ruff check && uv run ruff format --check && uv run pytest` and `cd web && bun run typecheck && bun test tests` all pass.
- [ ] **Step 3: Commit:** `docs(spec): record the full-floor decisions and the no-cuts call`
