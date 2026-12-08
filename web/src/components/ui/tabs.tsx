import { cn } from "@/lib/utils";

interface Props<T extends string> {
  label: string;
  value: T;
  tabs: { value: T; label: string; count?: number }[];
  onChange(value: T): void;
  className?: string;
}

// Figma's Tabs: the inspector's 40 px underline tab bar. Selected is text/primary with a
// 2 px underline.
export function Tabs<T extends string>({ label, value, tabs, onChange, className }: Props<T>) {
  return (
    <div role="tablist" aria-label={label} className={cn("flex h-10 shrink-0 gap-5 border-b border-line px-4", className)}>
      {tabs.map((t) => {
        const selected = t.value === value;
        return (
          <button
            key={t.value}
            type="button"
            role="tab"
            aria-selected={selected}
            onClick={() => onChange(t.value)}
            className={cn(
              "-mb-px flex h-10 cursor-pointer items-center gap-1.5 border-b-2 px-1 type-label-13 outline-none focus-visible:text-fg",
              selected ? "border-fg text-fg" : "border-transparent text-fg-secondary hover:text-fg",
            )}
          >
            {t.label}
            {t.count !== undefined && <span className="type-mono-12 text-fg-tertiary">{t.count}</span>}
          </button>
        );
      })}
    </div>
  );
}
