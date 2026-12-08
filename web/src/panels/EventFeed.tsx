import { Icon, type IconName } from "@/components/ui/icon";
import { cn } from "@/lib/utils";
import { formatClock } from "../replay/clock";
import type { FeedItem, FeedKind } from "../replay/feed";

// Figma's Event item: the icon says what kind of event; orange is a gate, red an anomaly or
// a breakdown.
const LOOK: Record<FeedKind, { icon: IconName; tone: string }> = {
  assign: { icon: "worker", tone: "text-fg-secondary" },
  gate: { icon: "gate", tone: "text-accent" },
  "truck-in-aisle": { icon: "truck", tone: "text-gate-truck" },
  flag: { icon: "alert", tone: "text-danger" },
  place: { icon: "box", tone: "text-fg-secondary" },
  down: { icon: "truck", tone: "text-danger" },
  up: { icon: "truck", tone: "text-fg-secondary" },
  dock: { icon: "truck", tone: "text-fg-secondary" },
  override: { icon: "sliders", tone: "text-accent" },
  cancel: { icon: "x", tone: "text-fg-tertiary" },
  catch: { icon: "alert", tone: "text-danger" },
};

export function EventFeed({ items, shiftStart, onPick }: { items: FeedItem[]; shiftStart: string; onPick(agent: string): void }) {
  if (items.length === 0) return <p className="px-4 py-3 type-body-13 text-fg-tertiary">Nothing has happened yet.</p>;
  return (
    <ol className="flex flex-col py-1" data-testid="events">
      {items.map((item, i) => {
        const { icon, tone } = LOOK[item.kind];
        const body = (
          <>
            <span className="shrink-0 pt-px type-mono-12 text-fg-tertiary">{formatClock(shiftStart, item.t)}</span>
            <Icon name={icon} size={14} className={cn("mt-0.5", tone)} />
            <span className="min-w-0 flex-1 type-body-13 text-fg">{item.text}</span>
          </>
        );
        return (
          <li key={`${item.t}-${i}`}>
            {item.agent ? (
              <button
                type="button"
                onClick={() => onPick(item.agent!)}
                className="flex w-full cursor-pointer gap-3 px-4 py-2 text-left outline-none hover:bg-hover focus-visible:bg-hover"
              >
                {body}
              </button>
            ) : (
              <div className="flex gap-3 px-4 py-2">{body}</div>
            )}
          </li>
        );
      })}
    </ol>
  );
}
