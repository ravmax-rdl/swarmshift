"""What a person does once they have a task: one generator per class of work."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace

from swarmshift.floor.layout import Aisle
from swarmshift.log.models import HandleEvent, PickEvent, PlaceEvent, SafetyCheckEvent
from swarmshift.log.writer import to_ms
from swarmshift.observe.state import PersonView
from swarmshift.sim.motion import Mover, SimGen
from swarmshift.sim.scenario import PersonSpec
from swarmshift.sim.work import (
    CountTask,
    LoadTask,
    PickLine,
    PickTask,
    PutawayTask,
    ReplenishTask,
    Task,
    UnloadTask,
)
from swarmshift.sim.world import START_NODE, World


def run_task(world: World, person: PersonSpec, mover: Mover, task: Task) -> SimGen:
    """Do a task with the mover the person is using: on foot, or the vehicle they ride.
    Returns None when it is done, or the reason it had to be given up."""
    if isinstance(task, PickTask):
        yield from do_pick_task(world, person, mover, task)
    elif isinstance(task, ReplenishTask):
        yield from do_replenish(world, mover, task)
    elif isinstance(task, UnloadTask):
        yield from do_unload(world, mover, task)
    elif isinstance(task, PutawayTask):
        return (yield from do_putaway(world, mover, task))
    elif isinstance(task, LoadTask):
        yield from do_load(world, mover, task)
    elif isinstance(task, CountTask):
        yield from do_count(world, person, mover, task)
    else:
        raise TypeError(f"no job for {type(task).__name__}")
    return None


def handle(world: World, mover: Mover, task: Task, action: str) -> SimGen:
    """Handle in place for the action's time, then log it."""
    t0 = world.env.now
    yield world.env.timeout(_handle_s(world, mover, action))
    _emit_handle(world, mover, task, mover.node, action, t0, world.env.now)


def _handle_s(world: World, mover: Mover, action: str) -> float:
    a = world.assumptions
    if action == "count":
        return a.count_time_s
    return a.reach_handle_s if mover.kind == "reach_truck" else a.forklift_handle_s


def _emit_handle(
    world: World, mover: Mover, task: Task, node: str, action: str, t0: float, t1: float
) -> None:
    world.writer.emit(
        HandleEvent(
            t=to_ms(t0),
            t1=to_ms(t1),
            agent=mover.track.agent,
            task=task.id,
            node=node,
            action=action,  # type: ignore[arg-type]
        )
    )


def lane_handle(
    world: World, mover: Mover, task: Task, slot: str, action: str, then=None
) -> SimGen:
    """Drive an aisle's lane end to end, handling at one slot on the way."""
    yield from lane_stops(world, mover, task, [(slot, action, then)])


def lane_stops(
    world: World, mover: Mover, task: Task, stops: list[tuple[str, str, Callable[[], None] | None]]
) -> SimGen:
    """Drive one aisle's lane end to end, handling at each (slot, action, then) on the way.
    The stops are in lane order; two at one slot are handled one after the other."""
    aisle = world.layout.aisle(stops[0][0].split(".")[0])
    yield from mover.walk_open(aisle.entry)
    world.truck_at(aisle.id, +1)
    yield from truck_admitted(world, mover, aisle)
    at_slot: dict[str, list[tuple[str, float, Callable[[], None] | None]]] = defaultdict(list)
    for slot, action, then in stops:
        at_slot[slot].append((action, _handle_s(world, mover, action), then))

    def on_stop(at: str, t0: float, t1: float) -> None:
        for action, handle_s, then in at_slot[at]:
            _emit_handle(world, mover, task, at, action, t0, t0 + handle_s)
            t0 += handle_s
            if then is not None:
                then()

    yield from mover.traverse(
        aisle,
        {slot: sum(h for _, h, _ in acts) for slot, acts in at_slot.items()},
        on_stop,
        on_exit=lambda: world.truck_at(aisle.id, -1),
    )


def truck_admitted(world: World, mover: Mover, aisle: Aisle) -> SimGen:
    """Hold a truck at an aisle's entry while the policy says so. A policy that keeps
    trucks and pickers apart has the driver look down the aisle first: anyone truly inside
    (seen by the data or not) is reported, and the driver waits until the aisle is empty.
    If the data places pickers inside but the driver sees no one, the driver reports the
    aisle empty and the system drops those stale records, so a lost check-out can't hold
    a truck, and the pickers queued behind it, for the rest of the shift."""
    env = world.env
    arrived_ms = world.now_ms()
    while hold_ms := world.policy.admit_truck(
        world.observed_state(), aisle.id, world.now_ms() - arrived_ms
    ):
        if (
            world.policy.separates_trucks
            and world.seen[aisle.id]
            and not world.inside[aisle.id]
            and not world.backout[aisle.id]
        ):
            stale = world.report_empty(aisle.id)
            world.writer.emit(
                SafetyCheckEvent(
                    t=world.now_ms(),
                    aisle=aisle.id,
                    truck=mover.track.agent,
                    unseen=[],
                    stale=stale,
                )
            )
            continue
        mover.start_wait("gate")
        yield env.any_of([world.floor_changed(), env.timeout(hold_ms / 1000)])
    if world.policy.separates_trucks and world.inside[aisle.id]:
        unseen = sorted(world.inside[aisle.id] - world.seen[aisle.id])
        world.writer.emit(
            SafetyCheckEvent(
                t=world.now_ms(), aisle=aisle.id, truck=mover.track.agent, unseen=unseen
            )
        )
        world.kpi.catch()
        while world.inside[aisle.id]:
            mover.start_wait("gate")
            yield world.floor_changed()
    mover.end_wait()


def do_replenish(world: World, mover: Mover, task: ReplenishTask) -> SimGen:
    """Lift a pallet at its source, then lower it at the face and fill the face."""
    storage, stock = world.storage, world.stock
    assert storage is not None and stock is not None
    take = lambda: storage.take(task.source, task.sku)  # noqa: E731
    refill = lambda: stock.refill(task.sku)  # noqa: E731
    if task.source in world.layout.overflow:
        lane = world.layout.aisle(task.aisle).slots
        if task.source in lane and lane.index(task.source) <= lane.index(task.slot):
            # The pallet sits before its face in the same lane: one pass lifts and lowers.
            stops = [(task.source, "lift", take), (task.slot, "lower", refill)]
            yield from lane_stops(world, mover, task, stops)
            return
        yield from lane_handle(world, mover, task, task.source, "lift", take)
    else:
        yield from mover.walk_open(task.source)
        yield from handle(world, mover, task, "lift")
        take()
    yield from lane_handle(world, mover, task, task.slot, "lower", refill)


def do_unload(world: World, mover: Mover, task: UnloadTask) -> SimGen:
    """Take the pallet off the truck, set it down in staging, and raise its putaway."""
    yield from mover.walk_open(task.dock)
    yield from handle(world, mover, task, "unload")
    yield from mover.walk_open(task.staging)
    putaway = PutawayTask(
        id=world.next_id("PA"),
        created_s=world.env.now,
        staging=task.staging,
        pallet=task.pallet,
        sku=task.sku,
    )
    world.add_task(putaway, node=task.staging, sku=task.sku)


def do_putaway(world: World, mover: Mover, task: PutawayTask) -> SimGen:
    """Lift the pallet at staging and put it in bulk reserve while reserve has a free
    position (every policy), otherwise where the policy places overflow. With no space
    anywhere the pallet stays in staging and the task is given up."""
    storage = world.storage
    assert storage is not None
    yield from mover.walk_open(task.staging)
    if storage.free_reserve() > 0:
        dest = storage.nearest_free_reserve(task.staging)
        storage.claim(dest)
        yield from handle(world, mover, task, "lift")
        yield from mover.walk_open(dest)
        yield from handle(world, mover, task, "lower")
        storage.store(dest, task.sku)
        return None
    placed = world.policy.place_overflow(world.observed_state(), task.sku, task.staging)
    if placed is None:
        return "no free space"
    free = storage.free_overflow()
    slots = placed.slots
    aisles = {slot.split(".")[0] for slot in slots}
    if not slots or len(aisles) != len(slots) or any(slot not in free for slot in slots):
        raise ValueError(
            f"policy {world.policy.name} placed overflow at {list(slots)}: each slot must be "
            "free and in its own aisle"
        )
    world.writer.emit(
        PlaceEvent(
            t=world.now_ms(),
            task=task.id,
            sku=task.sku,
            slots=list(slots),
            rule=placed.rule,
            reason=placed.reason,
        )
    )
    for slot in slots:
        storage.claim(slot)
    yield from handle(world, mover, task, "lift")
    for slot in slots:
        yield from lane_handle(
            world, mover, task, slot, "lower", lambda s=slot: storage.store(s, task.sku)
        )
    return None


def do_load(world: World, mover: Mover, task: LoadTask) -> SimGen:
    """Take a closed pallet from its staging lane onto its truck at the dock."""
    yield from mover.walk_open(task.staging)
    yield from mover.walk_open(task.dock)
    yield from handle(world, mover, task, "load")
    assert world.outbound is not None
    world.outbound.loaded(task.orders, world.env.now)


def enter_aisle(world: World, person: PersonSpec, mover: Mover, aisle: Aisle) -> SimGen:
    """Walk to an aisle's entry and wait there until the policy admits the person."""
    env = world.env
    yield from mover.walk_open(aisle.entry)
    arrived_ms = world.now_ms()
    view = PersonView(
        id=person.id, licences=frozenset(person.licences), role=person.role, node=mover.node
    )
    while hold_ms := world.policy.admit(
        world.observed_state(), view, aisle.id, world.now_ms() - arrived_ms
    ):
        mover.start_wait("gate")
        yield env.any_of([world.floor_changed(), env.timeout(hold_ms / 1000)])
    mover.end_wait()


def enter_pick_aisle(
    world: World,
    person: PersonSpec,
    mover: Mover,
    aisle: Aisle,
    remaining: list[str],
    skipped: set[str],
) -> SimGen:
    """`enter_aisle` for a pick list: while the picker is held at the entry, the policy may
    send them to another aisle on the list first. A list detours from each aisle at most
    once, so a picker never bounces between two gates. Returns the aisle entered."""
    env = world.env
    while True:
        yield from mover.walk_open(aisle.entry)
        arrived_ms = world.now_ms()
        view = PersonView(
            id=person.id, licences=frozenset(person.licences), role=person.role, node=mover.node
        )
        detour = None
        while hold_ms := world.policy.admit(
            world.observed_state(), view, aisle.id, world.now_ms() - arrived_ms
        ):
            if aisle.id not in skipped:
                detour = world.policy.detour(
                    world.observed_state(), view, aisle.id, tuple(remaining)
                )
                if detour is not None:
                    if detour.aisle not in remaining or detour.aisle == aisle.id:
                        raise ValueError(
                            f"policy {world.policy.name} detoured {person.id} to "
                            f"{detour.aisle}, which is not another aisle on its list "
                            f"{tuple(remaining)}"
                        )
                    break
            mover.start_wait("gate")
            yield env.any_of([world.floor_changed(), env.timeout(hold_ms / 1000)])
        mover.end_wait()
        if detour is None:
            return aisle
        skipped.add(aisle.id)
        aisle = world.layout.aisle(detour.aisle)


def do_count(world: World, person: PersonSpec, mover: Mover, task: CountTask) -> SimGen:
    """Count a list's faces front to back in one pass of the aisle, then go back."""
    layout, count_s = world.layout, world.assumptions.count_time_s
    aisle = layout.aisle(task.aisle)
    yield from enter_aisle(world, person, mover, aisle)
    per_slot: dict[str, list[str]] = defaultdict(list)
    for sku in task.faces:
        per_slot[layout.faces[sku].slot].append(sku)

    def on_stop(slot: str, t0: float, _t1: float) -> None:
        for k, sku in enumerate(per_slot[slot]):
            start = t0 + k * count_s
            _emit_handle(world, mover, task, slot, "count", start, start + count_s)
            face = layout.faces[sku].id  # the location, as the sweep lists it
            count_face(world, person.id, task.id, face, aisle.id, to_ms(start + count_s))

    yield from mover.traverse(
        aisle,
        {slot: count_s * len(skus) for slot, skus in per_slot.items()},
        on_stop,
        on_enter=lambda: world.check(aisle.id, +1, person.id),
        on_exit=lambda: world.check(aisle.id, -1, person.id),
    )
    yield from mover.walk_open(START_NODE)


def count_face(
    world: World, agent: str, task_id: str, face_id: str, aisle_id: str, at_ms: int
) -> None:
    """Count one face: scan the SKU truly there, with its units when faces hold stock. A
    share of counts is off by 1 to 3 units (a mismatch). If the scan arrives and the face
    is one of a swapped pair, both records are fixed (spec §5.3)."""
    found = world.records.sku_at(face_id)
    truth = ["wrong_location"] if world.records.recorded(found).id != face_id else []
    rng = world.streams.mismatches  # three draws every time, so the stream stays aligned
    off = rng.random() < world.assumptions.count_mismatch_share
    size, up = int(rng.integers(1, 4)), bool(rng.random() < 0.5)
    qty = world.stock.units(found) if world.stock is not None else None
    if qty is not None and off:
        qty += size if up or qty < size else -size
        truth.append("mismatch")
    seen = world.scan(
        agent,
        "count",
        face_id,
        aisle=aisle_id,
        task=task_id,
        sku=found,
        qty=qty,
        truth=truth or None,
        at_ms=at_ms,
    )
    if seen:
        world.records.fix_at(face_id)


def relocate(
    world: World, owed: dict[str, list[PickLine]], remaining: list[str], searched: set[str]
) -> None:
    """Send each line still owed to the face the system knows for its SKU now, as a
    handheld list would: a line whose SKU was flagged or recounted since the list was
    printed joins its new aisle's lines, or that aisle joins the end of the list. An aisle
    left with no lines drops off it. A line the picker has already found by searching
    stays where they found it."""
    for a in list(remaining):
        keep = []
        for ln in owed[a]:
            face = world.face_for(ln.sku)
            if face.id == ln.face or ln.sku in searched:
                keep.append(ln)
                continue
            moved = replace(ln, slot=face.slot, aisle=face.aisle, face=face.id)
            if face.aisle in remaining:
                owed[face.aisle].append(moved)
            else:
                owed[face.aisle] = [moved]
                remaining.append(face.aisle)
        owed[a] = keep
    remaining[:] = [a for a in remaining if owed[a]]


def do_pick_task(world: World, person: PersonSpec, mover: Mover, task: PickTask) -> SimGen:
    """Walk the pick list aisle by aisle, in the order the policy routes it, then take the
    order to its staging lane, or back to the depot when there is no outbound."""
    policy, layout = world.policy, world.layout
    licences = frozenset(person.licences)

    def view() -> PersonView:
        return PersonView(id=person.id, licences=licences, role=person.role, node=mover.node)

    temporary = person.group == "temporary"  # slower to pick, and to search (spec §5.3)
    pick_factor = world.assumptions.temporary_pick_factor if temporary else 1.0
    search_s = world.assumptions.search_penalty_s * (
        world.assumptions.temporary_search_factor if temporary else 1.0
    )
    remaining = list(world.aisle_order[task.id])
    owed = {a: list(world.stops_by_aisle[task.id][a]) for a in remaining}
    skipped: set[str] = set()  # aisles this list has detoured from, once each
    searched: set[str] = set()  # SKUs this picker found by searching, where they found them
    while remaining:
        if policy.live_lists:
            relocate(world, owed, remaining, searched)
        route = policy.next_aisle(world.observed_state(), view(), tuple(remaining))
        if route.aisle not in remaining:
            raise ValueError(
                f"policy {policy.name} routed {person.id} to {route.aisle}, "
                f"which is not on its list {tuple(remaining)}"
            )
        aisle = yield from enter_pick_aisle(
            world, person, mover, layout.aisle(route.aisle), remaining, skipped
        )
        lines = owed[aisle.id]
        per_slot: dict[str, list[tuple[PickLine, float, bool]]] = defaultdict(list)
        for ln in lines:
            if world.records.true(ln.sku).id != ln.face:  # the SKU isn't where the list says
                per_slot[ln.slot].append((ln, search_s, True))
                continue
            dur = world.streams.task_times.lognormal(
                world.pick_mu, world.assumptions.pick_time_sigma
            )
            per_slot[ln.slot].append((ln, round(float(dur) * pick_factor, 3), False))
        stops = {slot: round(sum(d for _, d, _ in items), 3) for slot, items in per_slot.items()}
        found: list[PickLine] = []  # lines found elsewhere after a search

        def on_stop(
            slot: str, t0: float, _t1: float, slot_lines=per_slot, a=aisle.id, found=found
        ) -> None:
            cursor = t0
            for ln, dur, wrong in slot_lines[slot]:
                world.writer.emit(
                    PickEvent(
                        t=to_ms(cursor),
                        t1=to_ms(cursor + dur),
                        agent=person.id,
                        task=task.id,
                        sku=ln.sku,
                        node=slot,
                        face=ln.face,
                        wrong_location=wrong,
                    )
                )
                cursor += dur
                if wrong:  # KPI 4; the line is now owed at its true face
                    world.kpi.wrong_location()
                    true = world.records.true(ln.sku)
                    found.append(replace(ln, slot=true.slot, aisle=true.aisle, face=true.id))
                    continue
                world.scan(
                    person.id,
                    "pick",
                    ln.face,
                    aisle=a,
                    task=task.id,
                    sku=ln.sku,
                    at_ms=to_ms(cursor),
                    truth=["wrong_location"] if world.records.is_wrong(ln.sku) else None,
                )
                if world.stock is not None and world.stock.pick(ln.sku, ln.units):
                    world.raise_replenish(ln.sku)

        left = yield from mover.traverse(
            aisle,
            stops,
            on_stop,
            on_enter=lambda a=aisle.id: world.check(a, +1, person.id),
            on_exit=lambda a=aisle.id: world.check(a, -1, person.id),
            backout_after_s=policy.backout_after_s,
            recheck_s=world.assumptions.backout_recheck_s,
            on_backout=lambda on, a=aisle.id: world.set_backout(a, on),
        )
        remaining.remove(aisle.id)
        if left:  # backed out: the lines still owed here go to the end of the list
            owed[aisle.id] = [ln for ln in lines if ln.slot in left]
            remaining.append(aisle.id)
        searched.update(ln.sku for ln in found)
        for ln in found:  # each joins its true aisle's owed lines, or that aisle joins the list
            if ln.aisle in remaining:
                owed[ln.aisle].append(ln)
            else:
                owed[ln.aisle] = [ln]
                remaining.append(ln.aisle)
    if task.dock is None:
        yield from mover.walk_open(START_NODE)
    else:  # the order goes to its dock's staging lane
        yield from mover.walk_open(layout.staging[task.dock])
        world.stage_order(task)
