import { cva, type VariantProps } from "class-variance-authority";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";
import { Icon, type IconName } from "./icon";

// Figma's Button. Primary is the one main action in a view (monochrome, inverts in dark);
// Accent (orange) only for canvas-level actions like Run simulation, at most one per screen;
// Secondary for everything else; Ghost in toolbars and table rows. Small (28) in dense
// panels, Medium (36) elsewhere.
const buttonVariants = cva(
  "inline-flex shrink-0 cursor-pointer items-center justify-center rounded-sm whitespace-nowrap transition-colors outline-none focus-visible:shadow-focus disabled:cursor-default disabled:text-fg-disabled",
  {
    variants: {
      variant: {
        primary: "bg-action text-fg-inverse hover:bg-action-hover disabled:bg-action-disabled",
        secondary:
          "border border-line bg-raised text-fg hover:border-line-strong hover:bg-hover disabled:border-line-subtle disabled:bg-action-disabled",
        ghost: "text-fg-secondary hover:bg-hover hover:text-fg",
        accent: "bg-accent text-fg-on-accent hover:bg-accent-hover disabled:bg-action-disabled",
        danger: "bg-danger text-fg-inverse hover:opacity-88 disabled:bg-action-disabled",
      },
      size: {
        sm: "h-7 gap-1 px-3 type-label-12",
        md: "h-9 gap-2 px-4 type-label-13",
      },
    },
    defaultVariants: { variant: "secondary", size: "sm" },
  },
);

type Props = ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & { leading?: IconName; trailing?: IconName };

export function Button({ className, variant, size, leading, trailing, children, type = "button", ...props }: Props) {
  return (
    <button type={type} className={cn(buttonVariants({ variant, size }), className)} {...props}>
      {leading && <Icon name={leading} />}
      {children}
      {trailing && <Icon name={trailing} />}
    </button>
  );
}

export { buttonVariants };
