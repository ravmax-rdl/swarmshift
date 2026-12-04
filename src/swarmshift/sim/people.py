"""One process per person: become free, ask the policy for work, do it, repeat."""

from __future__ import annotations

from swarmshift.log.models import AssignEvent, TaskDoneEvent, TaskStartEvent
from swarmshift.log.writer import to_ms
from swarmshift.observe.state import PersonView
from swarmshift.sim.jobs import do_pick_task
from swarmshift.sim.motion import Mover, SimGen
from swarmshift.sim.scenario import PersonSpec
from swarmshift.sim.world import World


def worker(world: World, person: PersonSpec, mover: Mover) -> SimGen:
    env, policy, kpi, writer = world.env, world.policy, world.kpi, world.writer
    kpi.set_free(env.now, person.id, True)
    licences = frozenset(person.licences)
    just_freed = True
    while True:
        view = PersonView(id=person.id, licences=licences, role=person.role, node=mover.node)
        world.free_people[person.id] = view
        if just_freed:
            just_freed = False
            world.free_since[person.id] = env.now
            world.wake()
        choice = policy.choose(world.observed_state(), view)
        if choice is None:
            world.open_assignment[person.id] = env.now
            world.waiters[person.id] = env.event()
            yield world.waiters[person.id]
            mover.track.wait(
                mover.node, "assignment", world.open_assignment.pop(person.id), env.now
            )
            continue
        if choice.task_id not in world.views or choice.task_id in world.assigned:
            raise ValueError(f"policy {policy.name} chose {choice.task_id}, which is not waiting")
        task = world.tasks[choice.task_id]
        world.mark_assigned(task.id)
        del world.free_people[person.id]
        kpi.task_waiting(env.now, task.cls, -1)
        kpi.set_free(env.now, person.id, False)
        now_ms = to_ms(env.now)
        writer.emit(
            AssignEvent(
                t=now_ms,
                task=task.id,
                agent=person.id,
                policy=policy.name,
                reason=choice.reason,
                scores=dict(choice.scores),
            )
        )
        writer.emit(TaskStartEvent(t=now_ms, task=task.id, agent=person.id))
        world.wake()
        yield from do_pick_task(world, person, mover, task)
        writer.emit(TaskDoneEvent(t=to_ms(env.now), task=task.id, agent=person.id))
        kpi.task_done()
        kpi.set_free(env.now, person.id, True)
        just_freed = True
