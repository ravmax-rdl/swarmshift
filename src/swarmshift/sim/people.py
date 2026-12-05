"""One process per person: become free, ask the policy for work, do it, repeat.

A finished task sends a done scan. If it is lost, the system learns the person is free
only when they radio in. A task that needs a vehicle is done on one. The engine reserves
the vehicle when the task is assigned; the person walks to the parking area, waits there
if none is free after all, and rides it. They keep it while their next task needs the
same kind, and park it first when it doesn't, or when there is nothing to do (spec §5.3).
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from swarmshift.log.models import AssignEvent, TaskDoneEvent, TaskStartEvent
from swarmshift.log.writer import to_ms
from swarmshift.observe.state import TASK_VEHICLE, PersonView
from swarmshift.policies.base import Choice
from swarmshift.sim.jobs import run_task
from swarmshift.sim.motion import Mover, SimGen
from swarmshift.sim.scenario import BreaksSpec, PersonSpec
from swarmshift.sim.vehicles import Vehicle
from swarmshift.sim.world import START_NODE, World


def absent_people(
    people: list[PersonSpec], share: float, rng: np.random.Generator
) -> frozenset[str]:
    """floor(share × n) people, drawn per seed from the id-sorted list, absent all shift."""
    k = math.floor(share * len(people))
    if k == 0:
        return frozenset()
    ids = sorted(p.id for p in people)
    return frozenset(str(i) for i in rng.choice(ids, size=k, replace=False))


def worker(world: World, person: PersonSpec, foot: Mover) -> SimGen:
    env, policy, kpi, writer = world.env, world.policy, world.kpi, world.writer
    kpi.set_free(env.now, person.id, True)
    licences = frozenset(person.licences)
    riding: Vehicle | None = None
    just_freed = True
    break_due = world.break_at.get(person.id)  # None once taken, or with no breaks
    while True:
        if riding is not None and riding.failing:  # broken down: park it, report it
            yield from park(world, foot, riding)
            riding = None
        target = world.sent.pop(person.id, None)  # a supervisor sent their vehicle somewhere
        if target is not None and riding is not None:
            kpi.set_free(env.now, person.id, False)
            yield from riding.mover.walk_open(target)
            kpi.set_free(env.now, person.id, True)
        if break_due is not None and env.now >= break_due:
            yield from take_break(world, person, foot, riding)
            riding, break_due, just_freed = None, None, True
            continue
        node = riding.mover.node if riding else foot.node
        view = PersonView(
            id=person.id,
            licences=licences,
            role=person.role,
            node=node,
            riding=riding.kind if riding else None,
            heavy_in_row=world.heavy_run.get(person.id, 0),
        )
        world.free_people[person.id] = view
        if just_freed:
            just_freed = False
            world.free_since[person.id] = env.now
            world.wake()
        held = world.held.get(person.id)
        if held:  # a supervisor's reassignment comes before the policy
            choice: Choice | None = Choice(task_id=held.pop(0), reason="Supervisor override")
            chosen_by = "override"
        else:
            choice, chosen_by = policy.choose(world.observed_state(), view), policy.name
        if choice is None:
            if riding is not None:  # nothing to do: park, so someone else can use it
                yield from park(world, foot, riding)
                riding = None
                continue
            world.open_assignment[person.id] = env.now
            waiter = world.waiters[person.id] = env.event()
            if break_due is None:
                yield waiter
            else:  # wait for work, or for the break, whichever comes first
                yield env.any_of([waiter, env.timeout(break_due - env.now)])
                if not waiter.triggered:
                    del world.waiters[person.id]
            foot.track.wait(foot.node, "assignment", world.open_assignment.pop(person.id), env.now)
            continue
        overridden = chosen_by == "override"
        if not overridden and (
            choice.task_id not in world.views or choice.task_id in world.assigned
        ):
            raise ValueError(f"policy {policy.name} chose {choice.task_id}, which is not waiting")
        task = world.tasks[choice.task_id]
        need = TASK_VEHICLE.get(task.cls)
        reserved = None
        if need is not None and (riding is None or riding.kind != need):
            assert world.pool is not None, f"{task.id} needs a {need}, and there are none"
            reserved = world.pool.reserve(need)
        if not overridden:  # a held task already left the queue
            world.mark_assigned(task.id)
            kpi.task_waiting(env.now, task.cls, -1)
        world.assignee[task.id] = person.id
        heavy = world.is_heavy(task)
        world.took(person.id, heavy)
        del world.free_people[person.id]
        kpi.set_free(env.now, person.id, False)
        now_ms = to_ms(env.now)
        writer.emit(
            AssignEvent(
                t=now_ms,
                task=task.id,
                agent=person.id,
                policy=chosen_by,
                reason=choice.reason,
                scores=dict(choice.scores),
            )
        )
        writer.emit(TaskStartEvent(t=now_ms, task=task.id, agent=person.id))
        world.task_started(task.id, (riding.mover if riding else foot).node)
        world.wake()
        if riding is not None and riding.kind != need:
            yield from park(world, foot, riding)
            riding = None
        if need is not None and riding is None:
            riding = yield from collect(world, person, foot, need, reserved)
        gave_up = yield from run_task(world, person, riding.mover if riding else foot, task)
        if gave_up is None:
            writer.emit(TaskDoneEvent(t=to_ms(env.now), task=task.id, agent=person.id))
            world.task_finished(task.id)
            world.done.add(task.id)
            kpi.task_done(person.id, heavy)
        else:
            world.cancel(task.id, gave_up, waiting=False)
        kpi.set_free(env.now, person.id, True)
        mover = riding.mover if riding else foot
        if not world.scan(person.id, "done", mover.node, task=task.id):
            yield from radio_in(world, mover)
        just_freed = True


def take_break(world: World, person: PersonSpec, foot: Mover, riding: Vehicle | None) -> SimGen:
    """A break of `length` from now: park any vehicle, walk to the depot, rest there. The
    system knows the schedule, so the person is not free, and not idle in KPI 1."""
    env = world.env
    ends = env.now + world.break_s
    world.free_people.pop(person.id, None)
    world.kpi.set_free(env.now, person.id, False)
    if riding is not None:
        yield from park(world, foot, riding)
    yield from foot.walk_open(START_NODE)
    foot.start_wait("break")
    yield env.timeout(max(0.0, ends - env.now))
    foot.end_wait()
    world.rested(person.id)
    world.kpi.set_free(env.now, person.id, True)


def break_starts(
    people: list[PersonSpec], spec: BreaksSpec, at_s: Callable[[str], int]
) -> dict[str, float]:
    """Person k in id order, absent or not, starts their break at starts[k mod len(starts)]."""
    ids = sorted(p.id for p in people)
    return {pid: float(at_s(spec.starts[k % len(spec.starts)])) for k, pid in enumerate(ids)}


def radio_in(world: World, mover: Mover) -> SimGen:
    """The done scan was lost, so the system doesn't know the person is free. They wait
    for work that never comes, then radio in (spec §5.4)."""
    mover.start_wait("radio")
    yield world.env.timeout(world.assumptions.radio_in_s)
    mover.end_wait()


def collect(
    world: World, person: PersonSpec, foot: Mover, kind: str, reserved: Vehicle | None
) -> SimGen:
    """Walk to the parking area and take the reserved vehicle, or wait for one."""
    pool = world.pool
    assert pool is not None
    yield from foot.walk_open(pool.parking)
    if reserved is not None and not reserved.up:  # it broke down while they walked over
        pool.release(reserved)
        reserved = pool.reserve(kind)
    while reserved is None:
        foot.start_wait("vehicle")
        yield pool.freed()
        reserved = pool.reserve(kind)
    foot.end_wait()
    foot.track.flush()
    pool.take(reserved, person.id)
    return reserved


def park(world: World, foot: Mover, vehicle: Vehicle) -> SimGen:
    """Drive back to the parking area, park, and step off."""
    pool = world.pool
    assert pool is not None
    yield from vehicle.mover.walk_open(pool.parking)
    pool.park(vehicle)
    foot.place(pool.parking)
