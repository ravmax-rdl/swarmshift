import { cn } from "@/lib/utils";

export interface Segment<T extends string> {
  value: T;
  label: string;
  disabled?: boolean;
  title?: string;
}

interface Props<T extends string> {
  label: string; // the group's accessible name
  value: T | null;
  segments: Segment<T>[];
  onChange(value: T): void;
  className?: string;
}

// Figma's Segmented control: 2 to 4 options; the selected one lifts onto a raised surface.
export function Segmented<T extends string>({ label, value, segments, onChange, className }: Props<T>) {
  return (
    <div role="radiogroup" aria-label={label} className={cn("inline-flex shrink-0 gap-0.5 rounded-sm bg-muted p-0.5", className)}>
      {segments.map((s) => {
        const selected = s.value === value;
        return (
          <button
            key={s.value}
            type="button"
            role="radio"
            aria-checked={selected}
            disabled={s.disabled}
            title={s.title}
            onClick={() => onChange(s.value)}
            className={cn(
              "flex h-7 cursor-pointer items-center justify-center rounded-xs border px-3 type-label-12 whitespace-nowrap outline-none transition-colors focus-visible:shadow-focus disabled:cursor-default disabled:text-fg-disabled",
              selected
                ? "border-line bg-raised text-fg shadow-elevation-1"
                : "border-transparent text-fg-secondary hover:text-fg",
            )}
          >
            {s.label}
          </button>
        );
      })}
    </div>
  );
}
