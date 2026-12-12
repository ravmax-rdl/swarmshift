// Director mode's scenes (spec §5.10, §5.14), numbered as the architecture doc numbers them.
// Each names its runs, the moment it starts from, the camera, the speed and the callouts,
// so every take is the same. Scene 5, the kept models' output and the models card, is shown
// only when `swarmshift keep` kept a model (spec §5.7: no model without a measured gain).
import type { RunLog } from "../log/types";
import type { ModelsManifest } from "../panels/model";
import type { Speed } from "../replay/clock";
import { DEFAULT_K_STAR, type FloorState } from "../replay/floorstate";
import type { Timeline } from "../replay/timeline";
import {
  type Callout,
  firstDown,
  firstFlag,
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
  aside?: "models" | "flow"; // a card beside the floor: the models card, or the flow curve
  needsKeptModel?: boolean; // shown only when the models folder keeps a model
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
        text: (m) => `${m.aisle} now holds more pickers than the cap of ${DEFAULT_K_STAR}. They queue single file while work waits.`,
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
    moment: (log, _timeline, floor) => {
      const closed = firstGateClosed(log);
      return closed && { ...closed, kStar: floor.kStar };
    },
    leadMs: 20_000,
    speed: 10,
    frameAisle: true,
    select: false,
    aside: "flow",
    callouts: [
      {
        from: -20_000,
        text: (m) => `Swarmshift caps each aisle at ${m.kStar ?? DEFAULT_K_STAR} pickers checked in.`,
      },
      {
        from: 0,
        text: (m) =>
          `${m.aisle} reaches the cap and its gate closes: the next picker headed there visits another aisle on their list first.`,
      },
    ],
  },
  {
    kind: "replay",
    id: 4,
    title: "A reach truck breaks down, with scans missing",
    runs: ["faults-swarmshift-0"],
    anchorRun: 0,
    moment: (log) => {
      const down = firstDown(log);
      const flag = down && firstFlag(log, down.t - 20_000);
      return down && flag ? { ...down, flag } : down;
    },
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
      {
        from: 0,
        at: (m) => m.flag?.t ?? null,
        text: (m) =>
          `The detector flags a scan of ${m.flag?.sku} at ${m.flag?.location}: a count of that face is queued` +
          (m.flag?.hint ? `, and the next picks of ${m.flag?.sku} go to ${m.flag.hint}.` : "."),
      },
    ],
  },
  {
    kind: "replay",
    id: 5,
    title: "The models that earned their place",
    runs: ["peak-swarmshift-0"],
    anchorRun: 0,
    // What shows depends on what was kept: the forecast strip only with the forecaster.
    moment: (log) => ({ t: TWO_HOURS, forecasts: log.events.some((e) => e.type === "forecast") }),
    leadMs: 0,
    speed: 60,
    frameAisle: false,
    select: false,
    aside: "models",
    needsKeptModel: true,
    callouts: [
      {
        from: 0,
        text: (m) =>
          m.forecasts
            ? "Above the floor: each class's forecast arrivals for the next 30 minutes, beside the last hour's average and what then arrived."
            : "On the floor, a ring marks each face whose scan the anomaly detector flagged in the last 5 minutes; a count of it is queued.",
      },
      {
        from: 600_000,
        text: () =>
          "Beside it: each model's offline test and whether the ablation kept it. A model stays only where it beat the rules alone.",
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

// Why a scene can't be shown with these models, or null when it can.
export function sceneRefusal(scene: Scene, models: ModelsManifest | null): string | null {
  if (scene.kind !== "replay" || !scene.needsKeptModel) return null;
  if (models?.kept?.length) return null;
  return `Scene ${scene.id} is shown only when a trained model measured a gain over the rules alone, and models.json keeps no model. Run swarmshift keep on the ablation to judge them.`;
}

// How to make a scene's run when the folder doesn't have it.
export function makeCommand(runId: string): string {
  const [, scenario, policy] = /^(.+)-([a-z]+)-0$/.exec(runId) ?? [];
  return `swarmshift run --scenario ${scenario} --policy ${policy} -o <runs>/${runId}.json.gz && swarmshift index --runs <runs>`;
}
