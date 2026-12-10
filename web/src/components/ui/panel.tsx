import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";

// Figma's Panel header: every docked panel's title, a mono meta count and an optional action.
// 44 px with a bottom border.
export function PanelHeader({
  title,
  meta,
  action,
  className,
  as: Heading = "h2",
}: {
  title: ReactNode;
  meta?: ReactNode;
  action?: ReactNode;
  className?: string;
  as?: "h2" | "h3";
}) {
  return (
    <div className={cn("flex h-11 shrink-0 items-center gap-2 border-b border-line px-4", className)}>
      <Heading className="min-w-0 flex-1 truncate type-heading-14 text-fg">{title}</Heading>
      {meta !== undefined && <span className="shrink-0 type-mono-12 text-fg-tertiary">{meta}</span>}
      {action}
    </div>
  );
}

export function Kbd({ className, ...props }: ComponentProps<"kbd">) {
  return (
    <kbd
      className={cn(
        "inline-flex h-5 min-w-5 shrink-0 items-center justify-center rounded-xs border border-line bg-subtle px-1 type-mono-12 text-fg-secondary",
        className,
      )}
      {...props}
    />
  );
}

export function Eyebrow({ className, ...props }: ComponentProps<"p">) {
  return <p className={cn("type-eyebrow-11 text-fg-tertiary", className)} {...props} />;
}
