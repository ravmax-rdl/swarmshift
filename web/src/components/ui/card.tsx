import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

// shadcn/ui's Card, in the viewer's palette.
export function Card({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("rounded-xl border border-border bg-card text-card-foreground", className)} {...props} />;
}

export function CardHeader({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("flex items-baseline justify-between gap-3 px-4 pt-3", className)} {...props} />;
}

export function CardTitle({ className, ...props }: ComponentProps<"h2">) {
  return <h2 className={cn("text-xs font-medium tracking-wide text-foreground uppercase", className)} {...props} />;
}

export function CardContent({ className, ...props }: ComponentProps<"div">) {
  return <div className={cn("px-4 pt-2 pb-3", className)} {...props} />;
}
