# Thin Slice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the thinnest real path end to end, and deploy it:
- a SimPy run of a 2-aisle floor with 3 FIFO pickers writes a real event log;
- the browser viewer plays that log;
- `swarmshift demo` serves it locally;
- CI checks every push, and CD publishes the viewer to Cloudflare Pages and the API to a Hugging Face Space.

The plan ends by freezing the log format at v1.0.0.

**Architecture:**
- A Python package `swarmshift` runs the simulation and writes one self-contained gzipped JSON log per run.
- A Vite + React + PixiJS viewer only replays logs. Its TypeScript types are generated from the Python log models, so the two ends can't drift.
- A small FastAPI app serves logs and the built viewer. GitHub Actions tests both ends and deploys them.

**Tech Stack:** Python 3.12, uv, SimPy, NumPy, pydantic v2, FastAPI, pytest, ruff · bun, Vite, React 19, TypeScript, PixiJS v8, json-schema-to-typescript, Playwright · GitHub Actions, Cloudflare Pages (wrangler), Hugging Face Docker Space (huggingface_hub)

**Spec:** `docs/superpowers/specs/2026-11-29-swarmshift-prototype-design.md`. This plan covers approach B's first step (§4, §5.13). Read §5.2 (lanes), §5.4 (observed state), §5.6 (KPIs), §5.8 (event log), §5.9 (run modes and hosting) and §5.12 (testing) before starting.

**Branch:** work on `thin-slice` and merge to `main` through a pull request. The PR is where CI runs and where the preview deploy appears.

**Owners:** default owners follow the 21 Nov split, but collaboration is fluid. Each task names a default owner.

## Global Constraints

- **Python:** `requires-python = ">=3.12,<3.13"`, managed with uv. The package is `swarmshift` under `src/swarmshift/`, and the console script is `swarmshift`.
- **Web:** everything lives in `web/` and uses bun (never npm, pnpm or yarn), with Vite, React, TypeScript and PixiJS v8.
- **Time in logs:** event times are integers in milliseconds since shift start, and the header carries the shift start as `"06:00"`.
- **Log file format:**
  - One gzipped JSON file per run, `{header, events, summary}`.
  - It is self-contained: the resolved layout is in the header.
  - The same spec on the same machine gives byte-identical files: gzip mtime 0 and no stored filename.
- **Randomness:** each source of randomness gets its own stream from `numpy.random.SeedSequence(seed).spawn`, in this fixed name order: `arrivals, task_times, scans, absences, ties, wrong_locations`.
- **Seeds:** integers from 0 to 999.
- **Policy isolation:** policies decide from `ObservedState` only, and nothing under `swarmshift/policies/` imports `swarmshift.sim` or `swarmshift.kpi`.
- **Assumptions:** every speed, time, rate and count lives in `data/assumptions.yaml` or a scenario/layout file, labelled with its source or as `assumption`.
- **Privacy:** synthetic worker IDs (`W01`, `W02`, …), no personal data, and no language model in any decision.
- **Paths:** paths inside scenario files resolve relative to the scenario file.
- **Commits:** small, `type(scope): description`, with no attribution trailers.
- **Log versions:** `0.1.0` while this plan runs. Task 20 sets `1.0.0`.

## Review Focus

1. **An old or future log opened in the viewer:** it shows `Unsupported log version X (viewer supports N.x)`, not a blank floor. Tested in Task 10.
2. **A file that isn't a Swarmshift log** (random bytes, a truncated gzip) dropped on the viewer: it shows `Not a Swarmshift log`. Tested in Task 10.
3. **A scenario with no work** (`lines_per_hour: 0`): the run still ends cleanly at shift end, each picker has one `assignment` wait, and every KPI is zero. Tested in Task 8.
4. **Tasks created after the last WMS export of the shift:** they never become visible or assigned, they count as unfinished, and no event goes past shift end. Tested in Task 8.
5. **A run id from the URL path of the hosted API:** `../`, encoded slashes or hidden names return 404 and never read outside the runs folder. Tested in Task 13.

---

### Task 1: Python project scaffold

**Owner:** Ravindu

**Files:**
- Create: `pyproject.toml`, `.python-version`, `src/swarmshift/__init__.py`, `src/swarmshift/__main__.py`, `src/swarmshift/cli.py`
- Test: `tests/test_cli.py`

**Interfaces:**
- Produces: `swarmshift.__version__ = "0.1.0"`, and `swarmshift.cli.main(argv: list[str] | None = None) -> int`, which uses argparse with subcommands. Later tasks add subcommands. `python -m swarmshift` calls `main()`.

- [ ] **Step 1: Write `pyproject.toml` and `.python-version`**
  - `.python-version`: `3.12`.
  - `pyproject.toml`:
    - name `swarmshift`, version `0.1.0`, `requires-python = ">=3.12,<3.13"`, `license = "Apache-2.0"`
    - dependencies: `simpy>=4.1`, `numpy>=2.1`, `pydantic>=2.9`, `pyyaml>=6.0`, `fastapi>=0.115`, `uvicorn>=0.32`
    - `[dependency-groups]`: `dev = ["pytest>=8.3", "ruff>=0.8", "httpx>=0.27"]` and `deploy = ["huggingface_hub>=0.26"]`
    - `[project.scripts] swarmshift = "swarmshift.cli:main"`
    - hatchling build backend, with wheel packages `["src/swarmshift"]`
    - ruff: `line-length = 100`, `target-version = "py312"`, lint select `["E","F","I","B","UP"]`
    - pytest: `testpaths = ["tests"]`

- [ ] **Step 2: Write the failing test**

```python
# tests/test_cli.py
from swarmshift.cli import main

def test_version_flag(capsys):
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "swarmshift 0.1.0"
```

- [ ] **Step 3: Run it to see it fail.** `uv sync && uv run pytest tests/test_cli.py -v`. Expected: FAIL, because `swarmshift.cli` is missing.
- [ ] **Step 4: Implement `main` with a `--version` flag** that prints `swarmshift 0.1.0` and returns 0. Add `__main__.py` that calls `raise SystemExit(main())`.
- [ ] **Step 5: Run the test and the linters.** `uv run pytest tests/test_cli.py -v && uv run ruff check && uv run ruff format --check`. Expected: PASS, with no lint errors.
- [ ] **Step 6: Commit.** `git add pyproject.toml .python-version uv.lock src tests && git commit -m "chore(py): scaffold swarmshift package with uv"`

---

### Task 2: Assumptions and layout geometry

**Owner:** Ravindu

**Files:**
- Create: `data/assumptions.yaml`, `data/layouts/tiny-2-aisle.yaml`, `data/layouts/scenario-warehouse.yaml`, `src/swarmshift/assumptions.py`, `src/swarmshift/floor/__init__.py`, `src/swarmshift/floor/layout.py`
- Test: `tests/floor/test_layout.py`

**Interfaces:**
- Produces:
  - `Assumptions`, a pydantic model with `picker_speed_mps: float`, `pick_time_mean_s: float`, `pick_time_sigma: float`, `wms_export_interval_s: int` and `kpi_tick_s: int`.
  - `load_assumptions(path: Path) -> Assumptions`
  - `LayoutSpec`, the YAML model: `name: str`, `aisles: int`, `bays_per_side: int`, `levels: int`, `bay_width_m: float`, `aisle_pitch_m: float`.
  - `Node(id: str, x_m: float, y_m: float, kind: Literal["slot","end","corridor","depot"])`
  - `Aisle(id: str, index: int, entry: str, exit: str, slots: list[str])`. `slots` is in travel order.
  - `Face(sku: str, aisle: str, slot: str, side: Literal["L","R"], level: int)`
  - `Layout(name, bay_width_m, nodes: dict[str, Node], aisles: list[Aisle], faces: dict[str, Face])`, with these methods:
    - `shortest_open_path(a: str, b: str) -> list[str]`
    - `path_length_m(path: list[str]) -> float`
    - `aisle(aisle_id: str) -> Aisle`
  - `load_layout(path: Path) -> Layout`

- [ ] **Step 1: Write the data files**

```yaml
# data/assumptions.yaml — every value is labelled with its source
picker_speed_mps: {value: 1.0, source: assumption}
pick_time_s: {mean: 12.0, sigma: 0.4, dist: lognormal, source: assumption}
wms_export_interval_s: {value: 300, source: assumption}
kpi_tick_s: {value: 60, source: design}
```

`tiny-2-aisle.yaml`: `aisles: 2, bays_per_side: 5, levels: 1, bay_width_m: 2.0, aisle_pitch_m: 3.0`.
`scenario-warehouse.yaml`: `aisles: 20, bays_per_side: 25, levels: 4, bay_width_m: 2.7, aisle_pitch_m: 3.0`, with a comment `# assumption; spec §5.2`.

- [ ] **Step 2: Write the failing tests**

```python
# tests/floor/test_layout.py
from pathlib import Path
import pytest
from swarmshift.floor.layout import load_layout

TINY = Path("data/layouts/tiny-2-aisle.yaml")
FULL = Path("data/layouts/scenario-warehouse.yaml")

def test_tiny_counts_and_faces():
    lay = load_layout(TINY)
    assert [a.id for a in lay.aisles] == ["A01", "A02"]
    assert all(len(a.slots) == 5 for a in lay.aisles)
    assert len(lay.faces) == 20
    assert (lay.faces["S0001"].slot, lay.faces["S0001"].side) == ("A01.s00", "L")
    assert (lay.faces["S0020"].slot, lay.faces["S0020"].side) == ("A02.s04", "R")

def test_alternating_direction():
    a1, a2 = load_layout(TINY).aisles
    assert (a1.entry, a1.exit, a1.slots[0]) == ("A01.f", "A01.b", "A01.s00")
    assert (a2.entry, a2.exit, a2.slots[0]) == ("A02.b", "A02.f", "A02.s04")

def test_open_path_uses_side_corridor_not_lanes():
    lay = load_layout(TINY)
    p = lay.shortest_open_path("depot", "A02.b")
    assert p == ["depot", "W.f", "W.b", "A01.b", "A02.b"]
    assert lay.path_length_m(p) == pytest.approx(20.0)
    around = lay.shortest_open_path("A01.f", "A01.b")
    assert around == ["A01.f", "W.f", "W.b", "A01.b"]
    assert not any(n.endswith(tuple(f".s{i:02d}" for i in range(5))) for n in around)

def test_full_layout_has_4000_faces():
    lay = load_layout(FULL)
    assert len(lay.aisles) == 20 and len(lay.aisles[0].slots) == 25
    assert len(lay.faces) == 4000
    assert lay.aisles[19].entry == "A20.b"
```

- [ ] **Step 3: Run them to see them fail.** `uv run pytest tests/floor -v`. Expected: FAIL with an import error.
- [ ] **Step 4: Implement `load_assumptions` and `load_layout`.**
  - **Coordinates:**
    - Aisle k (0-based) has id `A{k+1:02d}` and sits at `x = k·pitch`.
    - Slot i is `A..s{i:02d}`, at `y = (i+1)·bay_width`.
    - The front end `A...f` is at `y = 0`. The back end `A...b` is at `y = (bays+1)·bay_width`.
    - Corridor nodes: `W.f` and `W.b` at `x = −pitch`, and `E.f` and `E.b` at `x = aisles·pitch`.
    - `depot` is at `(−pitch, −bay_width)`.
  - **Direction:** even k enters at `f`, odd k enters at `b`. `slots` lists slots in travel order.
  - **Open graph:** every edge length is the Euclidean distance. The edges are:
    - the front chain `W.f–A01.f–…–E.f`
    - the back chain `W.b–…–E.b`
    - `W.f–W.b`, `E.f–E.b` and `depot–W.f`

    Lane slots are never in the open graph.
  - **Shortest path:** Dijkstra, breaking ties by node id so it is deterministic.
  - **Faces:** in order of aisle, bay, side (L then R), then level 1…levels, with SKU ids `S0001` upward.
- [ ] **Step 5: Run the tests.** `uv run pytest tests/floor -v`. Expected: PASS.
- [ ] **Step 6: Commit.** `git commit -m "feat(floor): add layout geometry and assumptions loader"`

---

### Task 3: Event-log models, writer and schema export

**Owner:** Ravindu. Review the models with Gihan, because this is the contract.

**Files:**
- Create: `src/swarmshift/log/__init__.py`, `src/swarmshift/log/models.py`, `src/swarmshift/log/writer.py`
- Test: `tests/log/test_models.py`

**Interfaces:**
- Produces, in `models.py` (all pydantic v2 with `ConfigDict(extra="forbid", frozen=True)`):
  - `SCHEMA_VERSION = "0.1.0"`
  - `WaitReason = Literal["slot","entry","truck","gate","assignment"]`
  - Header models:
    - `LayoutNode(id, x, y, kind)`
    - `LayoutAisle(id, entry, exit, slots)`
    - `LogLayout(name, bay_width_m, nodes: list[LayoutNode], aisles: list[LayoutAisle])`
    - `AgentInfo(id, kind: Literal["picker"], licences: list[str], group: Literal["permanent","temporary"], start_node: str)`
    - `RunSpecInfo(scenario: str, policy: str, seed: int)`
    - `RunHeader(schema_version, shift_start: str, shift_ms: int, run: RunSpecInfo, layout: LogLayout, agents: list[AgentInfo])`
  - Events. Each has `type: Literal[...]` and a start time `t: int`:
    - `MoveEvent(t, t1, agent, path: list[str])`
    - `WaitEvent(t, t1, agent, reason: WaitReason, node: str)`
    - `TaskCreatedEvent(t, task, cls: Literal["pick"], lines: int)`
    - `TaskVisibleEvent(t, task)`
    - `AssignEvent(t, task, agent, policy, reason: str, scores: dict[str, float])`
    - `TaskStartEvent(t, task, agent)`
    - `TaskDoneEvent(t, task, agent)`
    - `PickEvent(t, t1, agent, task, sku, node)`
    - `KpiEvent(t, idle_while_queued_ms, blocked_ms, tasks_done, tasks_waiting)`
  - `Event = Annotated[Union[...], Field(discriminator="type")]`
  - `RunSummary(idle_while_queued_ms, blocked_ms, tasks_created, tasks_done, tasks_unfinished)`
  - `RunLog(header: RunHeader, events: list[Event], summary: RunSummary)`
- Produces, in `writer.py`:
  - `to_ms(seconds: float) -> int`, which returns `int(round(seconds * 1000))`
  - `LogWriter(header)`, with `.emit(event) -> None` and `.finish(summary) -> RunLog`. `finish` sorts events stably by `t`.
  - `write_log(log: RunLog, path: Path) -> None`, which creates parent folders, uses `model_dump_json()`, and writes gzip at level 9 with `mtime=0` and no filename.
  - `read_log(path: Path) -> RunLog`
  - `export_schema(path: Path) -> None`, which writes `RunLog.model_json_schema()` as JSON with `indent=2, sort_keys=True` and a trailing newline.

- [ ] **Step 1: Write the failing tests.** Build a `sample_log()` helper in the test file containing one event of every type. Then:

```python
def test_roundtrip(tmp_path):
    log = sample_log(); write_log(log, tmp_path / "a.json.gz")
    assert read_log(tmp_path / "a.json.gz") == log

def test_byte_identical_and_zero_mtime(tmp_path):
    write_log(sample_log(), tmp_path / "a.json.gz"); write_log(sample_log(), tmp_path / "b.json.gz")
    a, b = (tmp_path / "a.json.gz").read_bytes(), (tmp_path / "b.json.gz").read_bytes()
    assert a == b and a[4:8] == b"\x00\x00\x00\x00"

def test_finish_sorts_stably():
    w = LogWriter(sample_header())
    for t, task in [(5, "a"), (1, "b"), (5, "c")]:
        w.emit(TaskVisibleEvent(type="task_visible", t=t, task=task))
    assert [e.task for e in w.finish(sample_summary()).events] == ["b", "a", "c"]

def test_unknown_event_type_rejected():
    raw = sample_log().model_dump(); raw["events"].append({"type": "bogus", "t": 0})
    with pytest.raises(ValidationError): RunLog.model_validate(raw)

def test_schema_has_type_discriminator(tmp_path):
    export_schema(tmp_path / "s.json")
    assert '"propertyName": "type"' in (tmp_path / "s.json").read_text()

def test_to_ms_rounds():
    assert (to_ms(2.0004), to_ms(2.0006), to_ms(0.1 + 0.2)) == (2000, 2001, 300)
```

- [ ] **Step 2: Run them to see them fail.** `uv run pytest tests/log -v`. Expected: FAIL with an import error.
- [ ] **Step 3: Implement the models and the writer** with the signatures above.
- [ ] **Step 4: Run the tests.** `uv run pytest tests/log -v`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(log): add event-log models, writer and schema export"`

---

### Task 4: Movement track and single-file aisle lanes

**Owner:** Ravindu

**Files:**
- Create: `src/swarmshift/log/track.py`, `src/swarmshift/sim/__init__.py`, `src/swarmshift/sim/motion.py`
- Test: `tests/sim/test_motion.py`

**Interfaces:**
- Consumes: `Layout` and `Aisle` (Task 2), `LogWriter`, `MoveEvent`, `WaitEvent`, `WaitReason` and `to_ms` (Task 3).
- Produces:
  - `Track(writer: LogWriter, agent: str)`:
    - `.hop(frm: str, to: str, t0_s: float, t1_s: float)`
    - `.wait(node: str, reason: WaitReason, t0_s: float, t1_s: float)`, which drops waits that round to 0 ms
    - `.flush()`

    `Track` holds at most one pending item, either a leg or a wait, and emits it when the next item can't merge with it, or on `flush()`:
    - Consecutive hops merge into one `MoveEvent` while each hop starts at the previous hop's end, in the same ms and at the same node.
    - Consecutive waits with the same reason and node merge in the same way. This is why an idle picker gets one `assignment` wait across export ticks.
    - A wait never merges with a leg, and a leg never merges with a wait.
  - `Lanes(env: simpy.Environment, layout: Layout)`, with `.slot(slot_id: str) -> simpy.Resource` (capacity 1).
  - `Mover(env, layout, lanes, track, speed_mps: float, start_node: str, on_wait: Callable[[WaitReason, int], None] | None = None)`:
    - `.node: str`
    - `walk_open(to: str)`, a generator that hops along `shortest_open_path`
    - `traverse(aisle: Aisle, stops: dict[str, float], on_stop: Callable[[str, float, float], None] | None = None)`, a generator. It raises `ValueError` unless `.node == aisle.entry`.
    - `close(now_s: float)`, which closes any open wait at `now_s` and flushes the track
- **Slot rule** (the tests depend on it):
  1. To move into slot k, request slot k.
  2. When it's granted, release the slot you hold, then travel one hop (`bay_width_m / speed_mps`).
  3. The exit hop releases the last slot when it starts.

  Wait reasons: waiting for the first slot is `"entry"`; any later wait is `"slot"`. `on_wait(reason, ms)` is called for each logged wait.

- [ ] **Step 1: Write the failing tests.** Use the tiny layout: bays are 2.0 m, so a hop at 1.0 m/s takes 2.0 s. Helper `events_for(writer, agent)` returns that agent's events in order.

```python
def test_single_traverse_is_one_leg():
    # one picker at A01.f, no stops
    [mv] = moves_of("P1")
    assert (mv.t, mv.t1) == (0, 12000)
    assert mv.path == ["A01.f", "A01.s00", "A01.s01", "A01.s02", "A01.s03", "A01.s04", "A01.b"]

def test_follower_blocked_behind_stopped_picker():
    # P1 enters at t=0 and stops 12 s at A01.s02; P2 enters at t=1.0, no stops
    assert waits_of("P2") == [
        WaitEvent(type="wait", t=1000, t1=2000, agent="P2", reason="entry", node="A01.f"),
        WaitEvent(type="wait", t=6000, t1=18000, agent="P2", reason="slot", node="A01.s01"),
    ]
    assert [(m.t, m.t1, m.path[0], m.path[-1]) for m in moves_of("P1")] == [
        (0, 6000, "A01.f", "A01.s02"), (18000, 24000, "A01.s02", "A01.b")]
    assert [(m.t, m.t1) for m in moves_of("P2")] == [(2000, 6000), (18000, 26000)]

def test_traverse_requires_entry():
    env, lay, mover = make_mover(start_node="A01.b")
    with pytest.raises(ValueError):
        env.process(mover.traverse(lay.aisle("A01"), stops={})); env.run()

def test_consecutive_assignment_waits_merge():
    w = LogWriter(sample_header()); tr = Track(w, "P1")
    tr.wait("depot", "assignment", 0, 300); tr.wait("depot", "assignment", 300, 600); tr.flush()
    assert [(e.t, e.t1) for e in w.finish(sample_summary()).events] == [(0, 600000)]

def test_walk_open_merges_into_one_leg():
    [mv] = moves_of("P1")  # walk_open from depot to A02.b
    assert mv.path == ["depot", "W.f", "W.b", "A01.b", "A02.b"] and (mv.t, mv.t1) == (0, 20000)
```

- [ ] **Step 2: Run them to see them fail.** `uv run pytest tests/sim/test_motion.py -v`. Expected: FAIL with an import error.
- [ ] **Step 3: Implement `Track`, `Lanes` and `Mover`** following the slot rule above. `Mover` remembers when an open wait started, so `close()` can finish it.
- [ ] **Step 4: Run the tests.** `uv run pytest tests/sim/test_motion.py -v`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(sim): add aisle lanes with single-file blocking"`

---

### Task 5: Scenario, seeded streams and pick work

**Owner:** Ravindu

**Files:**
- Create: `data/scenarios/tiny.yaml`, `src/swarmshift/sim/scenario.py`, `src/swarmshift/sim/rng.py`, `src/swarmshift/sim/work.py`
- Test: `tests/sim/test_work.py`

**Interfaces:**
- Produces:
  - `ScenarioSpec(name, layout: Path, assumptions: Path, shift: ShiftSpec(start: str, length_s: int), people: list[PersonSpec(id, licences: list[str], role: str, group)], orders: OrderSpec(lines_per_hour: float, lines_per_order: tuple[int, int]))`
  - `load_scenario(path: Path) -> ScenarioSpec`, which resolves paths relative to the file
  - `STREAM_NAMES` (the tuple from Global Constraints)
  - `Streams(seed: int)`, whose attributes are named after the streams, each a `numpy.random.Generator`. It raises `ValueError` outside 0–999.
  - `PickLine(sku: str, slot: str, aisle: str)` and `PickTask(id: str, created_s: float, lines: tuple[PickLine, ...])`, both frozen dataclasses. `PickTask.cls = "pick"`.
  - `generate_pick_tasks(scenario, layout, streams) -> list[PickTask]`
  - `s_shape_order(lines, layout) -> list[PickLine]`

- [ ] **Step 1: Write `data/scenarios/tiny.yaml`**
  - `name: tiny`
  - `layout: ../layouts/tiny-2-aisle.yaml`, `assumptions: ../assumptions.yaml`
  - `shift: {start: "06:00", length_s: 3600}`
  - people: `W01` and `W02` (`group: permanent`) and `W03` (`group: temporary`), all with `licences: [pick]` and `role: pick`
  - `orders: {lines_per_hour: 120, lines_per_order: [1, 5]}`
- [ ] **Step 2: Write the failing tests**

```python
def test_streams_are_independent():
    a, b = Streams(0), Streams(0)
    b.task_times.random(100)
    assert a.arrivals.random() == b.arrivals.random()

@pytest.mark.parametrize("seed", [-1, 1000])
def test_seed_bounds(seed):
    with pytest.raises(ValueError): Streams(seed)

def test_generation_is_deterministic_and_inside_shift():
    t0, t0b, t1 = gen(0), gen(0), gen(1)
    assert t0 == t0b and t0 != t1
    assert [t.id for t in t0][:3] == ["T0001", "T0002", "T0003"]
    assert all(t.created_s < 3600 and 1 <= len(t.lines) <= 5 for t in t0)
    assert all(len({l.sku for l in t.lines}) == len(t.lines) for t in t0)

def test_zero_rate_gives_no_tasks():
    assert gen(0, lines_per_hour=0) == []

def test_s_shape_order():
    lines = [line("S0012"), line("S0003"), line("S0020"), line("S0001")]
    assert [l.sku for l in s_shape_order(lines, tiny_layout())] == ["S0001", "S0003", "S0020", "S0012"]
```

- [ ] **Step 3: Run them to see them fail.** `uv run pytest tests/sim/test_work.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement.**
  - **Orders** arrive as a Poisson process. The mean gap is `3600 / (lines_per_hour / mean(lines_per_order))` seconds, drawn as exponentials from `streams.arrivals`.
  - **Lines per order** are a uniform integer in `[lo, hi]`.
  - **SKUs** are drawn uniformly without replacement within an order, from the sorted SKU list, all from `arrivals`.
  - Ids follow arrival order. Generation stops at `length_s`.
  - **S-shape order** sorts by aisle index, then by each slot's position in `aisle.slots`.
- [ ] **Step 5: Run the tests.** Expected: PASS.
- [ ] **Step 6: Commit.** `git commit -m "feat(sim): add scenario loading, seeded streams and pick work"`

---

### Task 6: Observed state, WMS export ticks and the FIFO policy

**Owner:** Malindu or Ravindu

**Files:**
- Create: `src/swarmshift/observe/__init__.py`, `src/swarmshift/observe/state.py`, `src/swarmshift/observe/wms.py`, `src/swarmshift/policies/__init__.py`, `src/swarmshift/policies/base.py`, `src/swarmshift/policies/fifo.py`
- Test: `tests/observe/test_wms.py`, `tests/policies/test_fifo.py`, `tests/policies/test_isolation.py`

**Interfaces:**
- Produces:
  - `visible_at_s(created_s: float, interval_s: int) -> float`. It rounds up to the next tick, and a time exactly on a tick counts as that tick.
  - `TaskView(id: str, cls: str, created_ms: int, visible_ms: int, first_aisle: str)`
  - `PersonView(id: str, licences: frozenset[str], role: str, node: str)`
  - `ObservedState(now_ms: int, waiting: tuple[TaskView, ...])`
  - `Choice(task_id: str, reason: str, scores: dict[str, float])`
  - `Policy`, a Protocol with `name: str` and `choose(state, person) -> Choice | None`
  - `ROLE_CLASSES = {"pick": frozenset({"pick"}), "count": frozenset({"count"})}`
  - `get_policy(name: str) -> Policy`. For an unknown name it raises `ValueError` listing the known names.
  - `FifoPolicy` with `name = "fifo"`. Its reason text is `f"FIFO · oldest {cls} task in role {role} · waited {m:.1f} min"`, and `scores` is `{}`.

- [ ] **Step 1: Write the failing tests**

```python
def test_visible_at_next_tick():
    assert (visible_at_s(190, 300), visible_at_s(300, 300), visible_at_s(0, 300)) == (300, 300, 0)

def test_fifo_takes_oldest_visible():
    st = state(tv("T0002", created_ms=50_000), tv("T0001", created_ms=10_000))
    assert FifoPolicy().choose(st, picker()).task_id == "T0001"

def test_fifo_ties_break_by_id():
    st = state(tv("T0009", created_ms=5), tv("T0003", created_ms=5))
    assert FifoPolicy().choose(st, picker()).task_id == "T0003"

def test_fifo_ignores_other_roles_and_empty_queue():
    assert FifoPolicy().choose(state(tv("T0001")), picker(role="count")) is None
    assert FifoPolicy().choose(state(), picker()) is None

def test_policies_never_import_sim_or_kpi():
    for f in Path("src/swarmshift/policies").rglob("*.py"):
        mods = imported_modules(ast.parse(f.read_text()))
        assert not any(m.startswith(("swarmshift.sim", "swarmshift.kpi")) for m in mods), f
```

- [ ] **Step 2: Run them to see them fail.** `uv run pytest tests/observe tests/policies -v`. Expected: FAIL.
- [ ] **Step 3: Implement** with the signatures above. FIFO filters on `cls ∈ ROLE_CLASSES[role] ∩ licences`, then takes the minimum by `(created_ms, id)`.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(policies): add observed state, WMS export ticks and FIFO"`

---

### Task 7: KPI counters

**Owner:** Malindu

**Files:**
- Create: `src/swarmshift/kpi/__init__.py`, `src/swarmshift/kpi/counters.py`
- Test: `tests/kpi/test_counters.py`

**Interfaces:**
- Consumes: `KpiEvent` and `RunSummary` (Task 3).
- Produces: `KpiCounters(people: dict[str, frozenset[str]])`, which maps a person id to the task classes they're licensed for. Its methods:
  - `set_free(now_s, person, free: bool)`
  - `task_waiting(now_s, cls: str, delta: int)`. Use +1 when a task is created and −1 when it's assigned. This tracks **true** state.
  - `add_blocked(ms: int)`
  - `task_done()`
  - `snapshot(now_s) -> KpiEvent`
  - `summary(now_s, tasks_created: int, tasks_unfinished: int) -> RunSummary`

  Idle time accumulates continuously. Before every change, add `(now − last) × (number of free people licensed for a class with waiting > 0)`.

- [ ] **Step 1: Write the failing tests**

```python
def test_idle_two_free_one_task():
    k = KpiCounters({"W01": frozenset({"pick"}), "W02": frozenset({"pick"})})
    k.set_free(0, "W01", True); k.set_free(0, "W02", True)
    k.task_waiting(10, "pick", +1)
    k.task_waiting(40, "pick", -1); k.set_free(40, "W01", False)
    assert k.snapshot(100).idle_while_queued_ms == 60_000

def test_no_idle_without_licensed_work():
    k = KpiCounters({"W01": frozenset({"count"})}); k.set_free(0, "W01", True)
    k.task_waiting(0, "pick", +1)
    assert k.snapshot(100).idle_while_queued_ms == 0

def test_blocked_sums():
    k = KpiCounters({}); k.add_blocked(1000); k.add_blocked(12000)
    assert k.snapshot(0).blocked_ms == 13000
```

- [ ] **Step 2: Run them to see them fail.** Expected: FAIL.
- [ ] **Step 3: Implement `KpiCounters`.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(kpi): add idle-while-queued and blocked counters"`

---

### Task 8: The run engine

**Owner:** Ravindu

**Files:**
- Create: `src/swarmshift/sim/engine.py`, `tests/fixtures/scenarios/tiny-idle.yaml`
- Test: `tests/sim/test_engine.py`

**Interfaces:**
- Consumes: everything from Tasks 2 to 7.
- Produces:
  - `RunSpec(scenario: Path, policy: str = "fifo", seed: int = 0)`, a pydantic model that validates seeds 0–999
  - `RunResult(log: RunLog)`
  - `run(spec: RunSpec) -> RunResult`

**Engine behaviour** (decided here; the implementer writes the code):
0. **Round every sampled duration and gap to whole milliseconds** (`round(x, 3)`) before it is used: inter-arrival gaps in Task 5 and pick times here. Platform maths libraries then can't move a time across a millisecond boundary, which keeps the golden log identical on Linux and Windows.
1. Load the scenario, layout and assumptions, create `Streams(seed)`, and generate the tasks. The header has `shift_start` from the scenario, `shift_ms = length_s·1000`, the resolved layout, and one agent per person (ids sorted) with `start_node = "depot"`.
2. **Arrivals:** one process emits `task_created` at each `created_s` and calls `task_waiting(+1)`.
3. **WMS export:** one process runs at each tick `k·interval` where the tick is `< length_s`. It emits `task_visible` for every task created at or before the tick, then triggers a shared `work_available` event and creates a new one for the next tick.
4. **One process per picker:**
   1. Build an `ObservedState`: visible, unassigned tasks, sorted by `(created_ms, id)`.
   2. Call `policy.choose`.
      - On `None`: record an `assignment` wait at the picker's node until `work_available` fires.
      - On a `Choice`: mark the task assigned, call `task_waiting(−1)` and `set_free(False)`, and emit `assign` then `task_start`.
   3. Order the lines with `s_shape_order` and group them by aisle. For each aisle: `walk_open(aisle.entry)`, then `traverse` with stops. Each line's pick time is drawn from `streams.task_times` as lognormal with `mu = ln(mean) − σ²/2`. Lines at the same slot add up, and each line emits its own `pick` event.
   4. Finally `walk_open("depot")`, emit `task_done`, and call `task_done()` and `set_free(True)`.
5. **KPI ticks:** a process emits `snapshot` every `kpi_tick_s`.
6. Run with `env.run(until=length_s)`, so nothing scheduled exactly at shift end runs. Then call `Mover.close(length_s)` for every picker, which closes the open `assignment`, `slot` and `entry` waits at shift end. The summary has `tasks_unfinished = created − done`.

- [ ] **Step 1: Write the failing tests.** `tests/fixtures/scenarios/tiny-idle.yaml` is `tiny.yaml` with `lines_per_hour: 0` and paths adjusted to this folder.

```python
def test_tiny_run_completes():
    log = run(RunSpec(scenario=TINY)).log
    s = log.summary
    assert s.tasks_created > 0 and s.tasks_done > 0
    starts = {(e.task, e.agent) for e in log.events if e.type == "task_start"}
    assert all((e.task, e.agent) in starts for e in log.events if e.type == "task_done")
    assert max(getattr(e, "t1", e.t) for e in log.events) <= 3_600_000

def test_blocked_kpi_matches_wait_events():
    log = run(RunSpec(scenario=TINY)).log
    assert log.summary.blocked_ms == sum(e.t1 - e.t for e in log.events
                                         if e.type == "wait" and e.reason in ("slot", "entry"))

def test_no_assignment_before_visible():
    log = run(RunSpec(scenario=TINY)).log
    vis = {e.task: e.t for e in log.events if e.type == "task_visible"}
    assert all(vis[e.task] <= e.t for e in log.events if e.type == "assign")

def test_late_tasks_never_visible():  # Review Focus 4
    log = run(RunSpec(scenario=TINY)).log
    late = {e.task for e in log.events if e.type == "task_created" and e.t > 3_300_000}
    seen = {e.task for e in log.events if e.type in ("task_visible", "assign")}
    assert late and not (late & seen) and log.summary.tasks_unfinished >= len(late)

def test_idle_scenario_runs_clean():  # Review Focus 3
    log = run(RunSpec(scenario=IDLE)).log
    waits = [e for e in log.events if e.type == "wait"]
    assert [(w.reason, w.t, w.t1) for w in waits] == [("assignment", 0, 3_600_000)] * 3
    assert log.summary.model_dump() == {"idle_while_queued_ms": 0, "blocked_ms": 0,
        "tasks_created": 0, "tasks_done": 0, "tasks_unfinished": 0}

def test_same_spec_same_bytes(tmp_path):
    for name in ("a", "b"): write_log(run(RunSpec(scenario=TINY)).log, tmp_path / f"{name}.gz")
    assert (tmp_path / "a.gz").read_bytes() == (tmp_path / "b.gz").read_bytes()
```

If `test_late_tasks_never_visible` finds no late tasks for seed 0, search seeds 0–9 in the test and use the first one that has some.

- [ ] **Step 2: Run them to see them fail.** `uv run pytest tests/sim/test_engine.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `run`** following the engine behaviour above.
- [ ] **Step 4: Run the whole Python suite.** `uv run pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(sim): add the run engine for FIFO pick shifts"`

---

### Task 9: CLI commands and the golden log

**Owner:** Ravindu

**Files:**
- Modify: `src/swarmshift/cli.py`
- Create: `src/swarmshift/log/index.py`, `tests/golden/tiny-fifo-0.json.gz` (generated)
- Test: `tests/test_cli_run.py`, `tests/test_golden.py`

**Interfaces:**
- Produces:
  - `swarmshift run --scenario PATH [--policy fifo] [--seed 0] -o OUT`. It creates missing parent folders. A bad seed exits with code 2 and a message containing `seed`.
  - `swarmshift log schema -o PATH`
  - `swarmshift index --runs DIR`, which writes `DIR/index.json`
  - `RunInfo(id: str, scenario: str, policy: str, seed: int, schema_version: str)`. The id is the file name without `.json.gz`.
  - `build_index(runs_dir: Path) -> list[RunInfo]`, sorted by id
  - `write_index(runs_dir: Path) -> Path`

- [ ] **Step 1: Write the failing tests**

```python
def test_run_writes_into_missing_dir(tmp_path):
    out = tmp_path / "new" / "dir" / "x.json.gz"
    assert main(["run", "--scenario", "data/scenarios/tiny.yaml", "--seed", "0", "-o", str(out)]) == 0
    assert read_log(out).header.run.seed == 0

def test_run_rejects_bad_seed(capsys):
    assert main(["run", "--scenario", "data/scenarios/tiny.yaml", "--seed", "1000", "-o", "x"]) == 2
    assert "seed" in capsys.readouterr().err

def test_hash_seed_does_not_change_output(tmp_path):
    for hs in ("1", "2"):
        subprocess.run([sys.executable, "-m", "swarmshift", "run", "--scenario",
                        "data/scenarios/tiny.yaml", "-o", str(tmp_path / f"{hs}.gz")],
                       env={**os.environ, "PYTHONHASHSEED": hs}, check=True)
    assert (tmp_path / "1.gz").read_bytes() == (tmp_path / "2.gz").read_bytes()

def test_index_lists_runs(tmp_path):
    for name, seed in (("b", 1), ("a", 0)):
        main(["run", "--scenario", "data/scenarios/tiny.yaml", "--seed", str(seed),
              "-o", str(tmp_path / f"{name}.json.gz")])
    idx = build_index(tmp_path)
    assert [(r.id, r.policy, r.seed) for r in idx] == [("a", "fifo", 0), ("b", "fifo", 1)]
    assert json.loads(write_index(tmp_path).read_text())[0]["scenario"] == "tiny"

# tests/test_golden.py
def test_golden_tiny_fifo(tmp_path):
    out = tmp_path / "g.json.gz"
    main(["run", "--scenario", "data/scenarios/tiny.yaml", "--seed", "0", "-o", str(out)])
    if os.environ.get("UPDATE_GOLDEN") == "1":
        shutil.copy(out, GOLDEN); pytest.skip("golden updated")
    assert out.read_bytes() == GOLDEN.read_bytes()
```

- [ ] **Step 2: Run them to see them fail.** Expected: FAIL.
- [ ] **Step 3: Implement the subcommands and `index.py`.**
- [ ] **Step 4: Generate the golden log, then run everything.** `UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py && uv run pytest -v`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(cli): add run, log schema and index commands with a golden log"`

---

### Task 10: Viewer scaffold, generated types and log loader

**Owner:** Gihan

**Files:**
- Create: `web/package.json`, `web/bun.lock`, `web/tsconfig.json`, `web/vite.config.ts`, `web/index.html`, `web/src/main.tsx`, `web/src/App.tsx`, `web/src/log/load.ts`
- Generated: `web/src/log/schema.json` and `web/src/log/types.ts`, committed
- Test: `web/tests/load.test.ts`

**Interfaces:**
- Consumes: the JSON Schema from `swarmshift log schema` (Task 9) and the golden log at `../tests/golden/tiny-fifo-0.json.gz`.
- Produces:
  - `SUPPORTED_MAJOR = 0`
  - `class LogLoadError extends Error`
  - `loadLogFromBytes(bytes: Uint8Array): Promise<RunLog>`. If the bytes start with `1f 8b` it gunzips them with `DecompressionStream("gzip")`; otherwise it parses them as plain JSON, in case a host has already decompressed the file.
  - `loadLogFromUrl(url: string): Promise<RunLog>`

  `RunLog` and the event types come from `types.ts`.

- [ ] **Step 1: Scaffold.**
  - `bun init` in `web/`.
  - Runtime dependencies: `react@^19`, `react-dom@^19`, `pixi.js@^8`.
  - Dev dependencies: `typescript`, `vite`, `@vitejs/plugin-react`, `@types/react`, `@types/react-dom`, `@types/bun`, `json-schema-to-typescript`, `@playwright/test`.
  - Scripts:
    - `dev`: `vite`
    - `build`: `tsc --noEmit && vite build`
    - `typecheck`: `tsc --noEmit`
    - `test`: `bun test tests`
    - `gen:types`: `json2ts -i src/log/schema.json -o src/log/types.ts`
    - `e2e`: `playwright test`
- [ ] **Step 2: Generate the types.** `uv run swarmshift log schema -o web/src/log/schema.json && cd web && bun run gen:types`. Expected: `types.ts` exports `RunLog`.
- [ ] **Step 3: Write the failing tests**

```ts
const golden = new Uint8Array(await Bun.file("../tests/golden/tiny-fifo-0.json.gz").arrayBuffer());
const reGzip = (mutate: (j: any) => void) => {
  const j = JSON.parse(Bun.gunzipSync(golden).toString()); mutate(j);
  return Bun.gzipSync(new TextEncoder().encode(JSON.stringify(j)));
};
test("loads the golden log", async () => {
  const log = await loadLogFromBytes(golden);
  expect(log.header.run.policy).toBe("fifo"); expect(log.events.length).toBeGreaterThan(0);
});
test("loads plain JSON too", async () => {
  expect((await loadLogFromBytes(Bun.gunzipSync(golden))).header.run.seed).toBe(0);
});
test("rejects an unsupported version", async () => {           // Review Focus 1
  await expect(loadLogFromBytes(reGzip(j => (j.header.schema_version = "9.0.0"))))
    .rejects.toThrow("Unsupported log version 9.0.0 (viewer supports 0.x)");
});
test("rejects non-logs and truncated files", async () => {    // Review Focus 2
  await expect(loadLogFromBytes(new Uint8Array([1, 2, 3]))).rejects.toThrow("Not a Swarmshift log");
  await expect(loadLogFromBytes(golden.slice(0, 100))).rejects.toThrow("Not a Swarmshift log");
});
```

- [ ] **Step 4: Run them to see them fail.** `cd web && bun test tests`. Expected: FAIL.
- [ ] **Step 5: Implement `load.ts`.** Keep `App.tsx` as a placeholder that renders `Swarmshift viewer` for now.
- [ ] **Step 6: Run the checks.** `bun test tests && bun run typecheck && bun run build`. Expected: PASS, and `web/dist/index.html` exists.
- [ ] **Step 7: Commit.** `git commit -m "feat(web): scaffold the viewer with generated log types and a loader"`

---

### Task 11: Replay timeline

**Owner:** Gihan

**Files:**
- Create: `web/src/replay/timeline.ts`
- Test: `web/tests/timeline.test.ts`

**Interfaces:**
- Consumes: `RunLog` and `MoveEvent` (Task 10).
- Produces: `buildTimeline(log: RunLog): Timeline`, where:

```ts
interface Timeline {
  durationMs: number; agents: string[];
  positionAt(agent: string, tMs: number): { x: number; y: number };
  stateAt(agent: string, tMs: number): "moving" | "waiting" | "picking" | "idle";
}
```

  **Positions:**
  - Each agent's move legs are sorted, and a lookup finds the leg for `t ∈ [t, t1]` by binary search.
  - Inside a leg, the agent moves along the path at constant speed, measured by the cumulative distance of the segments from node coordinates.
  - Between legs it stays at the previous leg's last node. Before its first leg it is at `start_node`.

- [ ] **Step 1: Write the failing tests.** Build a synthetic log with nodes `a(0,0)`, `b(10,0)` and `c(10,10)`, and a leg `[a,b,c]` from 0 to 20000.
  - `positionAt(10000)` is `(10,0)`, and `positionAt(15000)` is `(10,5)`.
  - Before the leg, the agent is at the `start_node` coordinates. After it, the agent is at `c`.
  - A wait from 25000 to 30000 keeps the agent at `c`, and `stateAt` returns `"waiting"`.
  - For the golden log, `durationMs` equals `header.shift_ms`, and every agent's position is finite at every 60000 ms step.
- [ ] **Step 2: Run them to see them fail.** `bun test tests/timeline.test.ts`. Expected: FAIL.
- [ ] **Step 3: Implement `timeline.ts`.**
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(web): add replay timeline with path interpolation"`

---

### Task 12: Floor view, clock and run selection

**Owner:** Gihan

**Files:**
- Create: `web/src/replay/clock.ts`, `web/src/floor/draw.ts`, `web/src/floor/FloorView.tsx`, `web/src/controls/Playback.tsx`, `web/src/source.ts`, `web/public/_headers`
- Modify: `web/src/App.tsx`
- Test: `web/tests/clock.test.ts`, `web/tests/source.test.ts`

**Interfaces:**
- Consumes: `buildTimeline` (Task 11) and `loadLogFromUrl` (Task 10).
- Produces:
  - `formatClock(shiftStart: string, tMs: number): string`
  - `PlaybackClock(durationMs)`, with:
    - `speed: 1 | 10 | 60 | 120`, `playing: boolean`, `tMs: number`
    - `tick(realDtMs)`, which advances by `realDt × speed`, clamps to the duration and stops at the end
    - `seek(tMs)`, which clamps to `[0, duration]`
  - `resolveSource(params: URLSearchParams, apiBase: string, fetchFn): Promise<{ kind: "url" | "api" | "static" | "none"; runs: RunInfo[]; logUrl?: string }>`. It tries, in order:
    1. `?log=URL`
    2. `GET {apiBase}/api/health` with a 2 s timeout, then `/api/runs`, using `?run=ID` or the first run, with `logUrl = {apiBase}/api/runs/{id}`
    3. `runs/index.json` on the viewer's own origin, with `logUrl = runs/{id}.json.gz`
    4. `none`, which shows the file picker and drop zone
  - `type RunInfo = { id: string; scenario: string; policy: string; seed: number; schema_version: string }`, declared in `source.ts`. It mirrors the Python `RunInfo` from Task 9, which is an API response and not part of the log schema.
  - `App` starts **paused** and reads `?t=MS` to seek. It renders `data-testid="clock"`, `data-testid="agent-count"` (text `"3 agents"`) and `data-testid="error"` for `LogLoadError` messages.
  - `API_BASE = import.meta.env.VITE_API_BASE ?? ""`
  - The floor is a plain PixiJS v8 `Application` (`await app.init({ resizeTo })`) mounted in a React ref. It draws aisles as rectangles from `.f` to `.b`, slots as ticks, and agents as circles that update every frame.
  - `web/public/_headers` contains `/runs/*` with `Content-Type: application/gzip` and `Cache-Control: public, max-age=300`.

- [ ] **Step 1: Write the failing tests**

```ts
test("formats the shift clock", () => {
  expect(formatClock("06:00", 3_600_000)).toBe("07:00:00");
  expect(formatClock("06:00", 61_500)).toBe("06:01:01");
});
test("clock clamps and stops at the end", () => {
  const c = new PlaybackClock(10_000); c.speed = 60; c.playing = true; c.tick(1_000);
  expect([c.tMs, c.playing]).toEqual([10_000, false]); c.seek(-5); expect(c.tMs).toBe(0);
});
test("source falls back from API to static index", async () => {
  const fetchFn = fakeFetch({ "/api/health": 503, "runs/index.json": [{ id: "tiny-fifo-0" }] });
  const s = await resolveSource(new URLSearchParams(""), "", fetchFn);
  expect([s.kind, s.logUrl]).toEqual(["static", "runs/tiny-fifo-0.json.gz"]);
});
test("source prefers ?log", async () => {
  const s = await resolveSource(new URLSearchParams("log=/x.json.gz"), "", fakeFetch({}));
  expect([s.kind, s.logUrl]).toEqual(["url", "/x.json.gz"]);
});
```

- [ ] **Step 2: Run them to see them fail.** Expected: FAIL.
- [ ] **Step 3: Implement** the clock, the source resolver, the drawing, the playback controls (play/pause, speed and a scrub slider) and the `App` wiring.
- [ ] **Step 4: Run the checks.** `bun test tests && bun run typecheck && bun run build`. Expected: PASS.
- [ ] **Step 5: Commit.** `git commit -m "feat(web): draw the floor, play back agents and pick a run source"`

---

### Task 13: API, `serve` and `demo`

**Owner:** Ravindu

**Files:**
- Create: `src/swarmshift/api/__init__.py`, `src/swarmshift/api/app.py`
- Modify: `src/swarmshift/cli.py`
- Test: `tests/api/test_app.py`

**Interfaces:**
- Consumes: `build_index` and `RunInfo` (Task 9), and `SCHEMA_VERSION` (Task 3).
- Produces: `create_app(runs_dir: Path, static_dir: Path | None = None, cors_origins: list[str] | None = None) -> FastAPI`.
  - `GET /api/health` returns `{"status": "ok", "schema_version": SCHEMA_VERSION}`.
  - `GET /api/runs` returns `list[RunInfo]`.
  - `GET /api/runs/{run_id}` returns the file with media type `application/gzip`. The `run_id` must match `^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$`, and the resolved path must sit inside `runs_dir`. Otherwise it returns 404.
  - If `static_dir` is set, it is mounted at `/` with `html=True`, after the API routes.
  - CORS allows `cors_origins` for GET and POST.
- `swarmshift serve [--runs runs] [--static web/dist] [--host 127.0.0.1] [--port 8000]`. It reads comma-separated origins from `SWARMSHIFT_CORS_ORIGINS`. If `--static` doesn't exist, it serves the API only and prints a warning.
- `swarmshift demo [--port 8000] [--no-browser]`:
  1. If `runs/` holds no `*.json.gz`, it runs the tiny scenario with seed 0 into `runs/tiny-fifo-0.json.gz`.
  2. It serves `web/dist` if that exists. Otherwise it prints ``Viewer not built: run `bun install && bun run build` in web/`` and serves the API only. Downloading the viewer from a release comes in a later plan.
  3. It opens `http://127.0.0.1:{port}/?run=tiny-fifo-0`.

- [ ] **Step 1: Write the failing tests** with `fastapi.testclient.TestClient`, against a temporary runs folder that holds the golden log as `tiny-fifo-0.json.gz`:
  - `/api/health` returns 200 with the schema version.
  - `/api/runs` lists `tiny-fifo-0`.
  - `/api/runs/tiny-fifo-0` returns the same bytes, with `content-type: application/gzip`.
  - **Review Focus 5:** `/api/runs/..%2F..%2Fetc%2Fpasswd`, `/api/runs/.hidden` and `/api/runs/nope` all return 404.
  - With a temporary `static_dir` containing `index.html`, `GET /` returns that file.
  - A request with an allowed `Origin` gets that value back in `access-control-allow-origin`.
- [ ] **Step 2: Run them to see them fail.** `uv run pytest tests/api -v`. Expected: FAIL.
- [ ] **Step 3: Implement `create_app`, `serve` and `demo`.**
- [ ] **Step 4: Run the tests, then check the demo by hand.**
  1. `uv run pytest -v`
  2. `(cd web && bun run build) && uv run swarmshift demo`

  Expected: the tests pass, the browser shows the tiny floor with 3 agents moving, and the clock advances.
- [ ] **Step 5: Commit.** `git commit -m "feat(api): serve runs and the built viewer, add demo command"`

---

### Task 14: End-to-end smoke test

**Owner:** Gihan

**Files:**
- Create: `web/playwright.config.ts`, `web/e2e/smoke.spec.ts`

**Interfaces:**
- Consumes: `swarmshift serve` (Task 13), the built viewer (Task 12) and the golden log (Task 9).

- [ ] **Step 1: Write the config.** Its `webServer` runs `uv run --project .. swarmshift serve --runs ../tests/golden --static dist --port 8765` and waits for `http://127.0.0.1:8765/api/health`. There is one Chromium project.
- [ ] **Step 2: Write the test**

```ts
test("replays the golden run", async ({ page }) => {
  await page.goto("http://127.0.0.1:8765/?run=tiny-fifo-0&t=600000");
  await expect(page.getByTestId("clock")).toHaveText("06:10:00");
  await expect(page.getByTestId("agent-count")).toHaveText("3 agents");
  await expect(page.locator("canvas")).toBeVisible();
  await page.screenshot({ path: "test-results/smoke.png" });
});
```

- [ ] **Step 3: Run it.** `cd web && bun run build && bunx playwright install chromium && bun run e2e`. Expected: 1 passed.
- [ ] **Step 4: Commit.** `git commit -m "test(web): add end-to-end replay smoke test"`

---

### Task 15: CI workflow

**Owner:** Ravindu

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Produces: a workflow named `CI/CD`, triggered on `push` to `main` and on `pull_request`, with two jobs named `python` and `web`. Tasks 17 and 18 add their deploy jobs to this same file with `needs: [python, web]`.
- Pin each action to its current major version, checked at execution with `gh api repos/<owner>/<action>/releases/latest --jq .tag_name`. The actions are `actions/checkout`, `astral-sh/setup-uv` (with its cache), `oven-sh/setup-bun` and `actions/upload-artifact`.

- [ ] **Step 1: Write the `python` job**, using the matrix `os: [ubuntu-latest, windows-latest]`. Steps: checkout, setup-uv, `uv sync --locked`, `uv run ruff check`, `uv run ruff format --check`, `uv run pytest`. The golden-log test running on both systems is the cross-platform check in spec §5.8.
- [ ] **Step 2: Write the `web` job** on ubuntu-latest. Steps:
  1. checkout, setup-uv, setup-bun, `uv sync --locked`
  2. `uv run swarmshift log schema -o web/src/log/schema.json`
  3. In `web/`: `bun install --frozen-lockfile`, `bun run gen:types`, `git diff --exit-code src/log`
  4. `bun run typecheck`, `bun test tests`, `bun run build`
  5. `bunx playwright install --with-deps chromium`, `bun run e2e`
  6. Upload `web/test-results` if the job fails.
- [ ] **Step 3: Check the workflow locally before pushing.** `uv run ruff check && uv run pytest && (cd web && bun test tests && bun run typecheck)`. Expected: everything passes.
- [ ] **Step 4: Commit, push the branch, and open the PR.** `git commit -m "ci(github): add checks for Python on Linux and Windows, viewer and e2e"`, then `git push -u origin thin-slice`, then `gh pr create --fill`, then `gh pr checks --watch`. Expected: `python (ubuntu-latest)`, `python (windows-latest)` and `web` all pass. Pushing is an outward action, so confirm with Ravindu first.

---

### Task 16: Deploy accounts and secrets (Ravindu, by hand)

**Owner:** Ravindu. Only the account owner can do these steps. If a guided script would help, generate one at execution time with the `mattpocock-skills:wizard` skill.

- [ ] **Step 1: Cloudflare.**
  1. `bunx wrangler login`
  2. `bunx wrangler pages project create swarmshift --production-branch main`
  3. Create an API token with **Account → Cloudflare Pages → Edit**.
  4. Note your Account ID.
- [ ] **Step 2: Hugging Face.**
  1. Create an access token with write scope.
  2. Choose the Space id `<hf-user>/swarmshift-api`. The deploy script creates the Space itself.
  3. Read the free-tier sleep and CPU rules, and note them in spec §8.
- [ ] **Step 3: GitHub secrets and variables**

```sh
gh secret set CLOUDFLARE_API_TOKEN && gh secret set CLOUDFLARE_ACCOUNT_ID && gh secret set HF_TOKEN
gh variable set PAGES_PROJECT --body swarmshift
gh variable set HF_SPACE_ID --body "<hf-user>/swarmshift-api"
gh variable set API_BASE --body "https://<hf-user>-swarmshift-api.hf.space"
gh variable set SWARMSHIFT_CORS_ORIGINS --body "https://swarmshift.pages.dev"
```

  Expected: `gh secret list` and `gh variable list` show all seven.

---

### Task 17: CD for the viewer (Cloudflare Pages)

**Owner:** Ravindu or Gihan

**Files:**
- Modify: `.github/workflows/ci.yml`, adding a `deploy-viewer` job

**Interfaces:**
- Consumes: the `CI/CD` workflow (Task 15), `swarmshift run` and `swarmshift index` (Task 9), the static source mode and `_headers` (Task 12), and the Task 16 secrets and variables.

- [ ] **Step 1: Add the `deploy-viewer` job.**
  - **When it runs:** `needs: [python, web]`, with `if: github.event_name == 'push' || github.event.pull_request.head.repo.full_name == github.repository`.
  - **Steps:**
    1. checkout, setup-uv, setup-bun, `uv sync --locked`
    2. `cd web && bun install --frozen-lockfile && VITE_API_BASE=${{ vars.API_BASE }} bun run build`
    3. `uv run swarmshift run --scenario data/scenarios/tiny.yaml --seed 0 -o web/dist/runs/tiny-fifo-0.json.gz`
    4. `uv run swarmshift index --runs web/dist/runs`
    5. `cloudflare/wrangler-action` (current major), with `apiToken` and `accountId` from secrets and `command: pages deploy web/dist --project-name=${{ vars.PAGES_PROJECT }} --branch=${{ github.head_ref || 'main' }}`
- [ ] **Step 2: Commit and push.** `git commit -m "ci(deploy): publish the viewer to Cloudflare Pages"` and `git push`. Expected: the PR shows a preview URL from wrangler's output in the `deploy-viewer` log.
- [ ] **Step 3: Check the preview.**
  - `curl -s <preview-url>/runs/index.json` returns `[{"id":"tiny-fifo-0",...}]`.
  - Opening `<preview-url>` shows the tiny floor playing.

---

### Task 18: CD for the API (Hugging Face Docker Space)

**Owner:** Ravindu

**Files:**
- Create: `deploy/space/Dockerfile`, `deploy/space/README.md`, `scripts/deploy_space.py`
- Modify: `.github/workflows/ci.yml`, adding a `deploy-api` job
- Test: `tests/deploy/test_space_bundle.py`

**Interfaces:**
- Consumes: `swarmshift serve` and `run` (Tasks 9 and 13), and the Task 16 secrets and variables.
- Produces:
  - `build_space_bundle(repo_root: Path, out_dir: Path) -> Path`. It copies `pyproject.toml`, `uv.lock`, `.python-version`, `src/`, `data/` (without `data/raw/`), `deploy/space/Dockerfile` and `deploy/space/README.md`. The tests import it by file path.
  - `main()`, which reads the `HF_TOKEN`, `HF_SPACE_ID` and `SWARMSHIFT_CORS_ORIGINS` environment variables, then:
    1. `HfApi(token=...).create_repo(HF_SPACE_ID, repo_type="space", space_sdk="docker", exist_ok=True)`
    2. `add_space_variable(HF_SPACE_ID, "SWARMSHIFT_CORS_ORIGINS", origins)`
    3. `upload_folder(repo_id=HF_SPACE_ID, repo_type="space", folder_path=bundle, commit_message=f"deploy {sha[:7]}")`, where `sha` comes from `GITHUB_SHA`, or `local` if it isn't set
- **Dockerfile:**
  - Base image `ghcr.io/astral-sh/uv:python3.12-bookworm-slim`, `WORKDIR /app`.
  - Copy the bundle, then `uv sync --locked --no-dev`.
  - `RUN .venv/bin/swarmshift run --scenario data/scenarios/tiny.yaml --seed 0 -o runs/tiny-fifo-0.json.gz`
  - `EXPOSE 7860`
  - `CMD [".venv/bin/swarmshift", "serve", "--runs", "runs", "--host", "0.0.0.0", "--port", "7860"]`

  Hugging Face runs the container as uid 1000. That's fine here because serving is read-only; later caching must write to `/tmp`.
- **Space README front matter:** `title: Swarmshift API`, `sdk: docker`, `app_port: 7860`, `license: apache-2.0`, `short_description: Replay and what-if API for the Swarmshift warehouse simulation`.

- [ ] **Step 1: Write the failing tests.**
  - The bundle contains `Dockerfile`, `README.md` (with `sdk: docker` and `app_port: 7860`), `src/swarmshift/__init__.py`, `data/scenarios/tiny.yaml` and `uv.lock`.
  - It contains none of `web/`, `tests/`, `runs/` or `data/raw/`.
- [ ] **Step 2: Run them to see them fail.** `uv run pytest tests/deploy -v`. Expected: FAIL.
- [ ] **Step 3: Implement the bundle, the Dockerfile, the README and `main()`.**
- [ ] **Step 4: Optional local check, if Docker is installed.**
  1. `uv run python -c "...build_space_bundle(Path('.'), Path('/tmp/space'))"`
  2. `docker build -t swarmshift-space /tmp/space && docker run -p 7860:7860 swarmshift-space`
  3. `curl localhost:7860/api/health`

  Expected: `{"status":"ok","schema_version":"0.1.0"}`.
- [ ] **Step 5: Add the `deploy-api` job.** It has `needs: [python, web]` and `if: github.event_name == 'push' && github.ref == 'refs/heads/main'`. Its steps are checkout, setup-uv, then `uv run --group deploy python scripts/deploy_space.py`, with env `HF_TOKEN: ${{ secrets.HF_TOKEN }}`, `HF_SPACE_ID: ${{ vars.HF_SPACE_ID }}` and `SWARMSHIFT_CORS_ORIGINS: ${{ vars.SWARMSHIFT_CORS_ORIGINS }}`.
- [ ] **Step 6: Commit.** `git commit -m "ci(deploy): publish the API to a Hugging Face Space"`. The deploy itself runs after the PR merges to `main` (Task 20, Step 4).

---

### Task 19: Size and speed probe on the full floor

**Owner:** Ravindu

**Files:**
- Create: `data/scenarios/size-probe.yaml`, `tests/sim/test_size_probe.py`
- Modify: the spec, §5.8 "Size budget"

**Interfaces:**
- Consumes: `load_scenario` (Task 5), `load_layout` (Task 2) and `swarmshift run` (Task 9).

- [ ] **Step 1: Write `size-probe.yaml`.**
  - `layout: ../layouts/scenario-warehouse.yaml`, and the same assumptions file as `tiny.yaml`
  - `shift: {start: "06:00", length_s: 28800}`
  - people `W01` to `W24`, all `pick` licence and role, with `W19` to `W24` as `temporary`
  - `orders: {lines_per_hour: 1600, lines_per_order: [1, 5]}`, labelled `# assumption: pick-only probe, spec §5.8`
- [ ] **Step 2: Write the test.** `test_size_probe_scenario_loads` checks that there are 24 people, the layout has 4000 faces, and the shift is 28800 s.
- [ ] **Step 3: Measure.** `time uv run swarmshift run --scenario data/scenarios/size-probe.yaml --seed 0 -o runs/size-probe.json.gz && ls -l runs/size-probe.json.gz`. The targets are 5 MB or less and 20 s or less.
- [ ] **Step 4: Record the measured size and time in spec §5.8**, with the date.
  - Over 5 MB: write down that replay logs use the 07:30–11:30 window.
  - Over 20 s: add an open item in §8 to optimise before the what-if API.
- [ ] **Step 5: Commit.** `git commit -m "docs(spec): record replay-log size and run time on the full floor"`

---

### Task 20: Freeze the log at v1.0.0

**Owner:** Ravindu and Gihan together, on Tue 1 Dec evening

**Files:**
- Modify: `src/swarmshift/log/models.py` (set `SCHEMA_VERSION = "1.0.0"`), `web/src/log/load.ts` (set `SUPPORTED_MAJOR = 1`), `web/tests/load.test.ts`, the spec §5.8 versioning line
- Regenerate: `web/src/log/schema.json`, `web/src/log/types.ts`, `tests/golden/tiny-fifo-0.json.gz`

- [ ] **Step 1: Update the viewer test.**
  - The unsupported-version message becomes `(viewer supports 1.x)`.
  - Add a case: a log with `schema_version` `"0.1.0"` is rejected with `Unsupported log version 0.1.0 (viewer supports 1.x)`.
- [ ] **Step 2: Change both constants and regenerate.**
  1. `uv run swarmshift log schema -o web/src/log/schema.json`
  2. `(cd web && bun run gen:types)`
  3. `UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py`
- [ ] **Step 3: Run everything.** `uv run pytest && (cd web && bun test tests && bun run typecheck && bun run build && bun run e2e)`. Expected: all pass.
- [ ] **Step 4: Update spec §5.8** to say "v1 frozen on 1 Dec 2026", commit, and merge.
  1. `git commit -m "feat(log): freeze event-log schema v1.0.0"`
  2. Push the branch, wait for `gh pr checks --watch` to go green, then merge the PR.
  3. After the merge: check that `deploy-viewer` and `deploy-api` are green, and that `curl https://<hf-user>-swarmshift-api.hf.space/api/health` returns `"schema_version":"1.0.0"`.

---

## After this plan

When v1 is frozen, write the next plans against real code, one per track:
1. **Full simulation:** the full floor, vehicles and all task classes, the complete observed state, scenarios and overrides, then the Swarmshift dispatcher and aisle controller. Ravindu.
2. **Baselines and grid:** greedy, Hungarian, the 240-run grid and `summary.json`. Malindu.
3. **Viewer:** split screen, reason cards, KPI board, director mode, panels. Gihan.
4. **ML and Optuna.** Ravindu.
5. **What-if API and releases:** jobs, cache, branching, the release workflow, and `demo` downloading the built viewer.
