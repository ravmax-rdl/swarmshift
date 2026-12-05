"""Scripted supervisor overrides (spec §5.8). Each one applies at its time or is rejected
with a reason, and both are logged, so a replay shows what the supervisor asked for and
what happened. Nothing before an override's time changes."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import simpy
from simpy.events import URGENT

from swarmshift.floor.layout import Layout, load_layout
from swarmshift.log.models import OverrideEvent
from swarmshift.observe.state import TASK_LICENCE
from swarmshift.sim.scenario import (
    Override,
    ReassignOverride,
    ScenarioSpec,
    SendVehicleOverride,
    check_overrides,
)

if TYPE_CHECKING:
    from swarmshift.sim.motion import SimGen
    from swarmshift.sim.world import World


def new_overrides(scenario: ScenarioSpec, extra: tuple[Override, ...]) -> tuple[Override, ...]:
    """The run's overrides less those repeating the scenario's, one for one. A branch from
    the viewer sends back every override its log lists, the scenario's among them, and each
    still applies once."""
    left = [as_strings(o) for o in scenario.overrides]
    kept = []
    for o in extra:
        key = as_strings(o)
        if key in left:
            left.remove(key)
        else:
            kept.append(o)
    return tuple(kept)


def resolve(scenario: ScenarioSpec, extra: tuple[Override, ...]) -> list[Override]:
    """The scenario's overrides and the run's new ones, sorted stably by time."""
    items = [*scenario.overrides, *new_overrides(scenario, extra)]
    return sorted(items, key=lambda o: scenario.at_s(o.t))


def run_overrides(
    scenario: ScenarioSpec, extra: tuple[Override, ...], layout: Layout | None = None
) -> list[Override]:
    """The overrides a run applies, checked against its scenario: ValueError if they don't fit."""
    items = resolve(scenario, extra)
    check_overrides(items, scenario, layout or load_layout(scenario.layout))
    return items


def as_strings(o: Override) -> dict[str, str]:
    return {k: str(v) for k, v in o.model_dump(mode="json").items()}


def first_at(env: simpy.Environment, delay: float) -> simpy.Event:
    """An event `delay` from now that fires before anything else due at that moment, so an
    override never depends on what else happens to be scheduled then. A task the WMS export
    shows at that same moment is not in the WMS yet."""
    event = simpy.Event(env)
    event._ok, event._value = True, None  # as simpy's Timeout does, at a higher priority
    env.schedule(event, URGENT, delay)
    return event


def overrides(world: World, items: list[Override], at_s: Callable[[str], int]) -> SimGen:
    for o in items:
        yield first_at(world.env, at_s(o.t) - world.env.now)
        if isinstance(o, ReassignOverride):
            applied, reason = reassign(world, o)
        else:
            applied, reason = send(world, o)
        world.writer.emit(
            OverrideEvent(t=world.now_ms(), spec=as_strings(o), applied=applied, reason=reason)
        )


def reassign(world: World, o: ReassignOverride) -> tuple[bool, str]:
    """Make a waiting task the worker's next one."""
    tid, who = o.task, o.worker
    if who in world.absent:
        return False, f"{who} is absent"
    task = world.tasks.get(tid)
    if task is None:
        return False, f"no task {tid}"
    if tid in world.cancelled:
        return False, f"{tid} was cancelled"
    if tid in world.done:
        return False, f"{tid} is already done"
    if tid in world.assignee:
        return False, f"{tid} is already assigned to {world.assignee[tid]}"
    if tid not in world.views:
        return False, f"{tid} is not in the WMS yet"
    licence = TASK_LICENCE[task.cls]
    if licence not in world.licences[who]:
        return False, f"{who} has no {licence} licence"
    world.hold(tid, who)
    return True, f"{tid} is {who}'s next task"


def send(world: World, o: SendVehicleOverride) -> tuple[bool, str]:
    """Send a vehicle's driver to a node once their current task is done."""
    assert world.pool is not None  # the scenario check makes sure the vehicle exists
    v = world.pool.get(o.vehicle)
    if not v.up or v.failing:
        return False, f"{v.id} is down"
    if v.driver is None:
        return False, f"{v.id} is parked; nobody is driving it"
    world.sent[v.driver] = o.to
    return True, f"Sending {v.id}'s driver {v.driver} to {o.to}"
