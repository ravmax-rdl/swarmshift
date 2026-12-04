"""What a person does once they have a task: one generator per class of work."""

from __future__ import annotations

from collections import defaultdict

from swarmshift.log.models import PickEvent
from swarmshift.log.writer import to_ms
from swarmshift.observe.state import PersonView
from swarmshift.sim.motion import Mover, SimGen
from swarmshift.sim.scenario import PersonSpec
from swarmshift.sim.work import PickLine, PickTask
from swarmshift.sim.world import START_NODE, World


def do_pick_task(world: World, person: PersonSpec, mover: Mover, task: PickTask) -> SimGen:
    """Walk the pick list aisle by aisle, in the order the policy routes it, then go back."""
    env, policy, layout = world.env, world.policy, world.layout
    licences = frozenset(person.licences)

    def view() -> PersonView:
        return PersonView(id=person.id, licences=licences, role=person.role, node=mover.node)

    remaining = list(world.aisle_order[task.id])
    while remaining:
        route = policy.next_aisle(world.observed_state(), view(), tuple(remaining))
        if route.aisle not in remaining:
            raise ValueError(
                f"policy {policy.name} routed {person.id} to {route.aisle}, "
                f"which is not on its list {tuple(remaining)}"
            )
        aisle = layout.aisle(route.aisle)
        yield from mover.walk_open(aisle.entry)
        arrived_ms = world.now_ms()
        while hold_ms := policy.admit(
            world.observed_state(), view(), aisle.id, world.now_ms() - arrived_ms
        ):
            mover.start_wait("gate")
            yield env.any_of([world.floor_changed(), env.timeout(hold_ms / 1000)])
        mover.end_wait()
        lines = world.stops_by_aisle[task.id][aisle.id]
        per_slot: dict[str, list[tuple[PickLine, float]]] = defaultdict(list)
        for ln in lines:
            dur = world.streams.task_times.lognormal(
                world.pick_mu, world.assumptions.pick_time_sigma
            )
            per_slot[ln.slot].append((ln, round(float(dur), 3)))
        stops = {slot: round(sum(d for _, d in items), 3) for slot, items in per_slot.items()}

        def on_stop(slot: str, t0: float, _t1: float, slot_lines=per_slot) -> None:
            cursor = t0
            for ln, dur in slot_lines[slot]:
                world.writer.emit(
                    PickEvent(
                        t=to_ms(cursor),
                        t1=to_ms(cursor + dur),
                        agent=person.id,
                        task=task.id,
                        sku=ln.sku,
                        node=slot,
                    )
                )
                cursor += dur

        yield from mover.traverse(
            aisle,
            stops,
            on_stop,
            on_enter=lambda a=aisle.id: world.check(a, +1),
            on_exit=lambda a=aisle.id: world.check(a, -1),
        )
        remaining.remove(aisle.id)
    yield from mover.walk_open(START_NODE)
