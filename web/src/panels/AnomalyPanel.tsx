import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { FlagEvent } from "../log/types";
import { flagRows } from "./model";

interface Props {
  flags: FlagEvent[]; // so far, newest first
  shiftStart: string;
}

const SHOWN = 8;

// The anomaly detector's flags so far (spec §5.10): what fired on which scan, where later
// picks of the SKU were sent, and the count it queued. It scores scans, never people.
export function AnomalyPanel({ flags, shiftStart }: Props) {
  const rows = flagRows(flags.slice(0, SHOWN), shiftStart);
  return (
    <Card data-testid="anomaly-panel">
      <CardHeader>
        <CardTitle>Flagged scans</CardTitle>
        <span className="text-[11px]">{flags.length} so far</span>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-xs">
        {rows.length === 0 && <p>No scan flagged yet.</p>}
        {rows.map((r, i) => (
          <div key={`${r.time}-${i}`} className="rounded-md border border-border px-2 py-1.5" data-testid="flag">
            <div className="flex items-center justify-between gap-2">
              <span className="text-foreground">
                {r.sku} at {r.location}
              </span>
              <span className="tabular-nums">{r.time}</span>
            </div>
            <div className="mt-0.5 text-[11px]">
              {r.by} · picks go to {r.hint} · count {r.count}
            </div>
          </div>
        ))}
        {flags.length > SHOWN && <p className="text-[11px]">and {flags.length - SHOWN} earlier</p>}
      </CardContent>
    </Card>
  );
}
