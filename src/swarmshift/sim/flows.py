"""Processes that drive a run from outside the people: work arriving, WMS exports, KPI ticks."""

from __future__ import annotations

from collections import defaultdict

from swarmshift.log.models import TaskCreatedEvent, TruckArriveEvent
from swarmshift.log.writer import to_ms
from swarmshift.observe.wms import visible_at_s
from swarmshift.sim.motion import SimGen
from swarmshift.sim.scenario import ScenarioSpec
from swarmshift.sim.work import PickTask, UnloadTask
from swarmshift.sim.world import World


def arrivals(world: World, tasks: list[PickTask]) -> SimGen:
    env = world.env
    for task in tasks:
        yield env.timeout(max(0.0, task.created_s - env.now))
        world.writer.emit(
            TaskCreatedEvent(
                t=to_ms(task.created_s), task=task.id, cls="pick", lines=len(task.lines)
            )
        )
        world.kpi.task_waiting(task.created_s, "pick", +1)


def exports(world: World, tasks: list[PickTask], shift_s: int) -> SimGen:
    """WMS export ticks: tasks created since the last tick become visible, then everyone
    waiting for work is asked again."""
    env, interval_s = world.env, world.assumptions.wms_export_interval_s
    due: dict[float, list[PickTask]] = defaultdict(list)
    for task in tasks:
        due[visible_at_s(task.created_s, interval_s)].append(task)
    tick = 0
    while tick < shift_s:
        yield env.timeout(tick - env.now)
        for task in due.get(tick, []):
            world.show(task, tick)
        for task in world.due_new(tick):
            world.show(task, tick)
        world.wake()
        tick += interval_s


def kpi_ticks(world: World) -> SimGen:
    while True:
        yield world.env.timeout(world.assumptions.kpi_tick_s)
        world.writer.emit(world.kpi.snapshot(world.env.now))


def inbound(world: World, scenario: ScenarioSpec) -> SimGen:
    """Inbound trucks: from `first` every `every_min` until `last`, at the inbound docks in
    turn. Each pallet is one unload task; its SKU is drawn from the inbound stream."""
    spec = scenario.inbound
    assert spec is not None
    env, layout = world.env, world.layout
    skus = sorted(layout.faces)
    at, last, k = scenario.at_s(spec.first), scenario.at_s(spec.last), 0
    while at <= last:
        yield env.timeout(at - env.now)
        dock = spec.docks[k % len(spec.docks)]
        world.writer.emit(TruckArriveEvent(t=world.now_ms(), dock=dock, pallets=spec.pallets))
        for _ in range(spec.pallets):
            sku = skus[int(world.streams.inbound.integers(len(skus)))]
            task = UnloadTask(
                id=world.next_id("UL"),
                created_s=env.now,
                dock=dock,
                staging=layout.staging[dock],
                pallet=world.next_id("IP"),
                sku=sku,
            )
            world.add_task(task, node=dock, sku=sku, dock=dock)
        at += spec.every_min * 60
        k += 1
