import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

// shadcn/ui's Badge, with the floor's state colours as variants.
const badgeVariants = cva(
  "inline-flex items-center rounded-md border px-1.5 py-0.5 text-[11px] leading-none whitespace-nowrap",
  {
    variants: {
      variant: {
        default: "border-border text-muted-foreground",
        ok: "border-ok/40 text-ok",
        warn: "border-warn/40 text-warn",
        bad: "border-bad/40 text-bad",
        info: "border-info/40 text-info",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export function Badge({ className, variant, ...props }: ComponentProps<"span"> & VariantProps<typeof badgeVariants>) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}
