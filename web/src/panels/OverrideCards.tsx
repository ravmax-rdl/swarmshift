import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { OverrideEvent } from "../log/types";
import { describeOverride } from "./model";

interface Props {
  overrides: OverrideEvent[];
  tMs: number;
}

// The supervisor's overrides, each applied or rejected with the simulation's reason. The
// ones still ahead of the replay are dimmed.
export function OverrideCards({ overrides, tMs }: Props) {
  return (
    <Card data-testid="overrides">
      <CardHeader>
        <CardTitle>Supervisor overrides</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-xs">
        {overrides.length === 0 && <p>No overrides in this run.</p>}
        {overrides.map((o, i) => {
          const past = o.t <= tMs;
          return (
            <div
              key={`${o.t}-${i}`}
              className={cn("rounded-md border border-border px-2 py-1.5", !past && "opacity-45")}
              data-testid="override"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-foreground">{describeOverride(o.spec)}</span>
                {past && <Badge variant={o.applied ? "ok" : "bad"}>{o.applied ? "✓ applied" : "✗ rejected"}</Badge>}
              </div>
              {past && <div className="mt-0.5 text-[11px]">{o.reason}</div>}
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
