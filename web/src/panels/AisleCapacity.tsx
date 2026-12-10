import { Icon } from "@/components/ui/icon";
import { cn } from "@/lib/utils";
import type { AisleRow } from "../replay/feed";

// Figma's Aisle capacity row: who is in the aisle against the cap k*, one slot each. A gated
// aisle turns orange with the people queued at its gate; one a truck holds turns amber.
export function AisleCapacity({ rows, kStar }: { rows: AisleRow[]; kStar: number }) {
  if (rows.length === 0) return <p className="px-4 py-3 type-body-13 text-fg-tertiary">Every aisle is empty.</p>;
  return (
    <div className="flex flex-col gap-0.5 p-2" data-testid="aisle-capacity">
      {rows.map((r) => {
        const gated = r.gate === "closed";
        const held = r.gate === "truck" || r.gate === "backout";
        const over = r.count > kStar;
        const slots = Math.max(kStar, r.count);
        return (
          <div
            key={r.id}
            className={cn("flex h-9 items-center gap-3 rounded-sm px-3", gated && "bg-accent-subtle", held && "bg-warn-subtle")}
            data-testid={`aisle-${r.id}`}
          >
            <span className="w-8 shrink-0 type-mono-13 text-fg">{r.id}</span>
            <span className="flex flex-1 gap-[3px]" aria-hidden>
              {Array.from({ length: slots }, (_, i) => (
                <span
                  key={i}
                  className={cn(
                    "h-2 flex-1 rounded-[2px]",
                    i >= r.count ? "bg-viz-grid" : gated ? "bg-accent" : held ? "bg-gate-truck" : i >= kStar ? "bg-danger" : "bg-viz-agent",
                  )}
                />
              ))}
            </span>
            <span
              className={cn(
                "w-8 shrink-0 text-right type-mono-12",
                gated ? "text-fg-accent" : over ? "text-fg-danger" : held ? "text-fg-warn" : "text-fg-secondary",
              )}
            >
              {r.count}/{kStar}
            </span>
            {(gated || held || r.queue > 0) && (
              <span
                className={cn(
                  "flex w-10 shrink-0 items-center justify-end gap-1 type-mono-12",
                  gated ? "text-fg-accent" : held ? "text-fg-warn" : "text-fg-secondary",
                )}
                title={`${r.queue} held at the aisle's ends`}
              >
                {(gated || held) && <Icon name={held ? "truck" : "gate"} size={14} label={held ? "Truck inside" : "Gated"} />}
                {r.queue > 0 && `+${r.queue}`}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}
