import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";
import { Icon, type IconName } from "./icon";
import { Tooltip } from "./tooltip";

const VARIANTS = {
  ghost: "text-fg hover:bg-hover",
  secondary: "border border-line bg-raised text-fg hover:border-line-strong hover:bg-hover",
  active: "border border-accent-line bg-accent-subtle text-fg-accent",
};

type Props = Omit<ComponentProps<"button">, "children"> & {
  icon: IconName;
  label: string; // its accessible name and its tooltip
  variant?: keyof typeof VARIANTS;
  tooltipSide?: "top" | "bottom";
};

// Figma's Icon button: 28 px square, for toolbars and the timeline. Active is a toggled-on
// tool. Always paired with a tooltip.
export function IconButton({ icon, label, variant = "ghost", tooltipSide = "bottom", className, type = "button", ...props }: Props) {
  return (
    <Tooltip text={label} side={tooltipSide}>
      <button
        type={type}
        aria-label={label}
        className={cn(
          "inline-flex size-7 shrink-0 cursor-pointer items-center justify-center rounded-sm transition-colors outline-none focus-visible:shadow-focus disabled:cursor-default disabled:text-fg-disabled",
          VARIANTS[variant],
          className,
        )}
        {...props}
      >
        <Icon name={icon} />
      </button>
    </Tooltip>
  );
}
