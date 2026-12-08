import { Icon } from "@/components/ui/icon";
import type { FlagEvent } from "../log/types";
import { flagRows } from "./model";

interface Props {
  flags: FlagEvent[]; // so far, newest first
  shiftStart: string;
}

const SHOWN = 8;

// The anomaly detector's flags so far (spec §5.10), as event items: what fired on which scan,
// where later picks of the SKU were sent, and the count it queued. It scores scans, never
// people.
export function AnomalyPanel({ flags, shiftStart }: Props) {
  const rows = flagRows(flags.slice(0, SHOWN), shiftStart);
  return (
    <div className="flex flex-col py-1" data-testid="anomaly-panel">
      {rows.length === 0 && <p className="px-4 py-2 type-body-13 text-fg-tertiary">No scan flagged yet.</p>}
      {rows.map((r, i) => (
        <div key={`${r.time}-${i}`} className="flex gap-3 px-4 py-2" data-testid="flag">
          <span className="shrink-0 pt-px type-mono-12 text-fg-tertiary">{r.time}</span>
          <Icon name="alert" size={14} className="mt-0.5 text-danger" />
          <span className="flex min-w-0 flex-1 flex-col gap-0.5">
            <span className="type-body-13 text-fg">
              {r.sku} at {r.location}
            </span>
            <span className="type-mono-12 text-fg-tertiary">
              {r.by} · {r.hint === "none" ? "no other face for picks" : `picks go to ${r.hint}`} · count {r.count}
            </span>
          </span>
        </div>
      ))}
      {flags.length > SHOWN && <p className="px-4 py-2 type-mono-12 text-fg-tertiary">and {flags.length - SHOWN} earlier</p>}
    </div>
  );
}
