import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

// Figma's Tooltip: an inverse pill, one line, shown on hover or keyboard focus. Anything
// longer belongs in the reason card. `align` keeps it on screen beside an edge.
export function Tooltip({
  text,
  side = "bottom",
  align = "center",
  children,
}: {
  text: string;
  side?: "top" | "bottom";
  align?: "start" | "center" | "end";
  children: ReactNode;
}) {
  return (
    <span className="group/tip relative inline-flex">
      {children}
      <span
        role="tooltip"
        className={cn(
          "pointer-events-none absolute z-50 flex h-7 items-center rounded-sm bg-inverse px-2 type-label-12 whitespace-nowrap text-fg-inverse opacity-0 shadow-elevation-2 transition-opacity delay-300 group-hover/tip:opacity-100 group-has-focus-visible/tip:opacity-100",
          side === "bottom" ? "top-full mt-1.5" : "bottom-full mb-1.5",
          align === "center" && "left-1/2 -translate-x-1/2",
          align === "start" && "left-0",
          align === "end" && "right-0",
        )}
      >
        {text}
      </span>
    </span>
  );
}
