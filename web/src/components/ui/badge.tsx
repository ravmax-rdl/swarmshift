import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

// Figma's Badge: a 20 px pill. Neutral by default; Accent marks the selected or gated item;
// Success and Danger only for outcomes.
const badgeVariants = cva("inline-flex h-5 shrink-0 items-center justify-center gap-1 rounded-full px-2 type-label-12 whitespace-nowrap", {
  variants: {
    tone: {
      neutral: "bg-muted text-fg-secondary",
      accent: "border border-accent-line bg-accent-subtle text-fg-accent",
      success: "bg-success-subtle text-fg-success",
      danger: "bg-danger-subtle text-fg-danger",
      warn: "bg-warn-subtle text-fg-warn",
      outline: "border border-line text-fg-secondary",
      inverse: "bg-inverse text-fg-inverse",
    },
  },
  defaultVariants: { tone: "neutral" },
});

type Props = ComponentProps<"span"> & VariantProps<typeof badgeVariants> & { dot?: boolean };

export function Badge({ className, tone, dot = false, children, ...props }: Props) {
  return (
    <span className={cn(badgeVariants({ tone }), className)} {...props}>
      {dot && <span aria-hidden className="size-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

// The mono status chips of the Round 2 panels: APPLIED, REJECTED, KEPT, DROPPED, MET.
const chipVariants = cva("inline-flex shrink-0 items-center rounded-full px-1.5 py-0.5 type-mono-12 whitespace-nowrap uppercase", {
  variants: {
    tone: {
      neutral: "bg-muted text-fg-tertiary",
      success: "bg-success-subtle text-fg-success",
      danger: "bg-danger-subtle text-fg-danger",
      warn: "bg-warn-subtle text-fg-warn",
      accent: "bg-accent-subtle text-fg-accent",
    },
  },
  defaultVariants: { tone: "neutral" },
});

export function Chip({ className, tone, ...props }: ComponentProps<"span"> & VariantProps<typeof chipVariants>) {
  return <span className={cn(chipVariants({ tone }), className)} {...props} />;
}
