import { COLORS } from "./draw";

const hex = (n: number) => `#${n.toString(16).padStart(6, "0")}`;

function Swatch({
  color,
  label,
  shape = "dot",
}: {
  color: number;
  label: string;
  shape?: "dot" | "bar" | "diamond" | "ring";
}) {
  const cls = {
    dot: "size-2 rounded-full",
    bar: "h-2 w-3 rounded-[2px]",
    diamond: "size-2 rotate-45",
    ring: "size-2.5 rounded-full border-2",
  }[shape];
  const style = shape === "ring" ? { borderColor: hex(color) } : { background: hex(color) };
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={cls} style={style} />
      {label}
    </span>
  );
}

// What the floor's colours mean. Text stays grey; the swatch beside it carries the colour.
export function Legend({ kStar, flags = false }: { kStar: string; flags?: boolean }) {
  return (
    <div className="mt-2 flex flex-col gap-1 text-[11px]" data-testid="legend">
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        <Swatch color={COLORS.state.moving} label="moving" />
        <Swatch color={COLORS.state.picking} label="picking" />
        <Swatch color={COLORS.state.handling} label="handling" />
        <Swatch color={COLORS.state.waiting} label="waiting" />
        <Swatch color={COLORS.state.searching} label="searching a wrong location" />
        <Swatch color={COLORS.state.idle} label="idle" />
        <Swatch color={COLORS.state.break} label="on break" />
        <Swatch color={COLORS.state.down} label="vehicle down" />
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        <span>Aisle, people against the cap of {kStar}:</span>
        <Swatch color={COLORS.occupancy.below} label="below" shape="bar" />
        <Swatch color={COLORS.occupancy.at} label="at" shape="bar" />
        <Swatch color={COLORS.occupancy.above} label="over" shape="bar" />
        <span>Gate:</span>
        <Swatch color={COLORS.gate.open} label="open" shape="bar" />
        <Swatch color={COLORS.gate.closed} label="closed" shape="bar" />
        <Swatch color={COLORS.gate.truck} label="truck inside" shape="bar" />
        <Swatch color={COLORS.gate.backout} label="backing out" shape="bar" />
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        <span>Waiting task:</span>
        <Swatch color={COLORS.task.pick} label="pick list" shape="diamond" />
        <Swatch color={COLORS.task.replenish} label="pallet move" shape="diamond" />
        <Swatch color={COLORS.task.unload} label="dock work" shape="diamond" />
        <Swatch color={COLORS.task.count} label="count" shape="diamond" />
        <span>Truck:</span>
        <Swatch color={COLORS.truck.inbound} label="in" shape="bar" />
        <Swatch color={COLORS.truck.outbound} label="out" shape="bar" />
        <span>Overflow put:</span>
        <Swatch color={COLORS.place.larder} label="near its face" shape="bar" />
        <Swatch color={COLORS.place.scatter} label="split" shape="bar" />
        <Swatch color={COLORS.place.nearest} label="nearest" shape="bar" />
        {flags && <Swatch color={COLORS.flag} label="flagged scan's face" shape="ring" />}
      </div>
    </div>
  );
}
