import { Chip } from "@/components/ui/badge";
import { Tile } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { OverrideEvent } from "../log/types";
import { describeOverride } from "./model";

interface Props {
  overrides: OverrideEvent[];
  tMs: number;
}

// Figma's Override cards: the supervisor's calls, each applied or rejected with the
// simulation's reason. The ones still ahead of the replay are dimmed.
export function OverrideCards({ overrides, tMs }: Props) {
  return (
    <div className="flex flex-col gap-2 p-4" data-testid="overrides">
      {overrides.length === 0 && <p className="type-body-13 text-fg-tertiary">No overrides in this run.</p>}
      {overrides.map((o, i) => {
        const past = o.t <= tMs;
        const [time, ...action] = describeOverride(o.spec).split(" ");
        return (
          <Tile key={`${o.t}-${i}`} className={cn("flex flex-col gap-1.5", !past && "opacity-45")} data-testid="override">
            <div className="flex items-center gap-2">
              <span className="type-mono-12 text-fg-tertiary">{time}</span>
              <span className="min-w-0 flex-1 type-label-13 text-fg">{action.join(" ")}</span>
              {past && <Chip tone={o.applied ? "success" : "danger"}>{o.applied ? "Applied" : "Rejected"}</Chip>}
            </div>
            {past && <p className="type-body-13 text-fg-secondary">{o.reason}</p>}
          </Tile>
        );
      })}
    </div>
  );
}
