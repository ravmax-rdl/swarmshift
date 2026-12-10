import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

// A raised surface: the KPI tile's and the legend's card (surface/raised, border/default,
// radius/md).
export function Card({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("rounded-md border border-line bg-raised text-fg", className)} {...props} />;
}

// The Round 2 panels' lighter card: override cards, run status (border/subtle, radius/sm).
export function Tile({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("rounded-sm border border-line-subtle bg-raised px-3 py-2.5 text-fg", className)} {...props} />;
}
