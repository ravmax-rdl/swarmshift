// Director mode's scenes (spec §5.10, §5.14), numbered as the architecture doc numbers them.
// Each names its runs, the moment it starts from, the camera, the speed and the callouts,
// so every take is the same. Scene 5, the forecast strip, comes with a model that gains.
import type { RunLog } from "../log/types";
import type { Speed } from "../replay/clock";
import type { FloorState } from "../replay/floorstate";
import type { Timeline } from "../replay/timeline";
import {
  type Callout,
  firstDown,
  firstGateClosed,
  firstOverCap,
  firstUnseenCatch,
  type Moment,
  nextAssign,
} from "./anchors";

export interface ReplayScene {
  kind: "replay";
  id: number;
  title: string;
  runs: string[]; // one run, or two side by side
  anchorRun: number; // which run the moment is found in
  moment(log: RunLog, timeline: Timeline, floor: FloorState): Moment | null;
  leadMs: number; // start this long before the moment
  speed: Speed;
  frameAisle: boolean; // frame the moment's aisle
  select: boolean; // open the reason card for the moment's worker
  callouts: Callout[];
}

export interface BoardScene {
  kind: "board";
  id: number;
  title: string;
  scenario: string;
  metric: string;
}

export type Scene = ReplayScene | BoardScene;

const TWO_HOURS = 7_200_000;

export const SCENES: Scene[] = [
  {
    kind: "replay",
    id: 1,
    title: "The problem: FIFO at the peak",
    runs: ["peak-fifo-0"],
    anchorRun: 0,
    moment: (log, timeline, floor) => firstOverCap(log, timeline, floor),
    leadMs: 30_000,
    speed: 10,
    frameAisle: true,
    select: false,
    callouts: [
      {
        from: -30_000,
        text: () => "FIFO at the peak: each person takes the oldest task in their role, wherever it is.",
      },
      {
        from: 0,
        text: (m) => `${m.aisle} now holds more pickers than the cap of 3. They queue single file while work waits.`,
      },
    ],
  },
  {
    kind: "replay",
    id: 2,
    title: "The dispatcher offers a task, with its reason",
    runs: ["peak-fifo-0", "peak-swarmshift-0"],
    anchorRun: 1,
    moment: (log) => nextAssign(log, TWO_HOURS),
    leadMs: 5_000,
    speed: 10,
    frameAisle: false,
    select: true,
    callouts: [
      { from: -5_000, text: () => "Same orders, same seed, one clock: FIFO on the left, Swarmshift on the right." },
      {
        from: 0,
        text: (m) =>
          `${m.agent} gets a task. The card shows each class's stimulus against their threshold, as the dispatcher logged it.`,
      },
    ],
  },
  {
    kind: "replay",
    id: 3,
    title: "The aisle cap holds entry to a full aisle",
    runs: ["peak-swarmshift-0"],
    anchorRun: 0,
    moment: (log) => firstGateClosed(log),
    leadMs: 20_000,
    speed: 10,
    frameAisle: true,
    select: false,
    callouts: [
      { from: -20_000, text: () => "Swarmshift caps each aisle at 3 pickers checked in." },
      {
        from: 0,
        text: (m) =>
          `${m.aisle} reaches the cap and its gate closes: the next picker waits at the gate or takes other work.`,
      },
    ],
  },
  {
    kind: "replay",
    id: 4,
    title: "A reach truck breaks down, with scans missing",
    runs: ["faults-swarmshift-0"],
    anchorRun: 0,
    moment: (log) => firstDown(log),
    leadMs: 20_000,
    speed: 10,
    frameAisle: false,
    select: false,
    callouts: [
      {
        from: -20_000,
        text: () => "The faults day: peak orders, one scan in five missing, and a reach truck about to fail.",
      },
      {
        from: 0,
        text: (m) => `${m.vehicle} breaks down. Its pallet moves wait for the other trucks until it is back.`,
      },
    ],
  },
  {
    kind: "board",
    id: 6,
    title: "Test results: every scenario against FIFO on the same seeds",
    scenario: "peak",
    metric: "idle_min",
  },
  {
    kind: "replay",
    id: 7,
    title: "A limit of the data: the scans miss a picker",
    runs: ["scans20-swarmshift-0"],
    anchorRun: 0,
    moment: (log) => firstUnseenCatch(log),
    leadMs: 15_000,
    speed: 10,
    frameAisle: true,
    select: false,
    callouts: [
      { from: -15_000, text: () => "One scan in five never reaches the system, so the floor it sees can be wrong." },
      {
        from: 0,
        text: (m) =>
          `The driver's check finds ${m.agent} in ${m.aisle}, whom the scans missed, and stops ${m.vehicle}. The data was wrong; the check caught it.`,
      },
    ],
  },
  {
    kind: "replay",
    id: 8,
    title: "Scale: a 40-aisle floor",
    runs: ["large-swarmshift-0"],
    anchorRun: 0,
    moment: () => ({ t: TWO_HOURS }),
    leadMs: 0,
    speed: 60,
    frameAisle: false,
    select: false,
    callouts: [
      {
        from: 0,
        text: () => "The same code on 40 aisles and 8,000 SKUs. A WMS export comes in through the CSV adapter.",
      },
    ],
  },
];

export function sceneById(id: number): Scene | null {
  return SCENES.find((s) => s.id === id) ?? null;
}

// How to make a scene's run when the folder doesn't have it.
export function makeCommand(runId: string): string {
  const [, scenario, policy] = /^(.+)-([a-z]+)-0$/.exec(runId) ?? [];
  return `swarmshift run --scenario ${scenario} --policy ${policy} -o <runs>/${runId}.json.gz && swarmshift index --runs <runs>`;
}
