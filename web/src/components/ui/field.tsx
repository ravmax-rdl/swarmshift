import { type ComponentProps, type ReactNode, useId } from "react";
import { cn } from "@/lib/utils";
import { Icon } from "./icon";

// Figma's Input and Select: a 36 px field with its label above and a hint or error below.
// Focus is an orange border and a 3 px ring; an error is a red border and red hint.
const FIELD =
  "h-9 w-full rounded-sm border bg-raised px-3 type-body-14 text-fg outline-none transition-colors placeholder:text-fg-tertiary hover:border-line-strong focus:border-focus focus:shadow-focus disabled:border-line-subtle disabled:bg-action-disabled disabled:text-fg-disabled";

interface FieldProps {
  label: string;
  hint?: ReactNode;
  error?: ReactNode;
  className?: string;
  children(id: string, describedBy: string | undefined, invalid: boolean): ReactNode;
}

export function Field({ label, hint, error, className, children }: FieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  const note = error ?? hint;
  return (
    <div className={cn("flex min-w-0 flex-col gap-2", className)}>
      <label htmlFor={id} className="type-label-12 text-fg-secondary">
        {label}
      </label>
      {children(id, note ? noteId : undefined, Boolean(error))}
      {note && (
        <p id={noteId} className={cn("type-body-13", error ? "text-fg-danger" : "text-fg-tertiary")}>
          {note}
        </p>
      )}
    </div>
  );
}

export function Input({ className, "aria-invalid": invalid, ...props }: ComponentProps<"input">) {
  return <input className={cn(FIELD, invalid ? "border-danger" : "border-line", className)} aria-invalid={invalid} {...props} />;
}

// A native select, so it keeps the browser's keyboard and screen-reader behaviour, dressed
// as Figma's Select trigger.
export function Select({ className, size = "md", ...props }: Omit<ComponentProps<"select">, "size"> & { size?: "sm" | "md" }) {
  return (
    <span className={cn("relative inline-flex min-w-0", size === "md" && "w-full", className)}>
      <select
        className={cn(
          FIELD,
          "cursor-pointer appearance-none border-line pr-9",
          size === "sm" && "h-7 px-2 pr-7 type-label-12",
        )}
        {...props}
      />
      <Icon
        name="chevron-down"
        className={cn("pointer-events-none absolute top-1/2 -translate-y-1/2 text-fg-secondary", size === "sm" ? "right-1.5" : "right-3")}
      />
    </span>
  );
}

// Figma's Checkbox (16 px) with its Label/13 at space/2.
export function Checkbox({ label, className, ...props }: Omit<ComponentProps<"input">, "type"> & { label: string }) {
  return (
    <label className={cn("inline-flex cursor-pointer items-center gap-2 type-label-13 text-fg", className)}>
      <span className="relative inline-flex size-4 shrink-0">
        <input
          type="checkbox"
          className="peer size-4 cursor-pointer appearance-none rounded-xs border border-line-strong bg-raised outline-none checked:border-action checked:bg-action focus-visible:shadow-focus disabled:border-line-subtle disabled:bg-action-disabled"
          {...props}
        />
        <Icon name="check" size={12} className="pointer-events-none absolute top-0.5 left-0.5 text-fg-inverse opacity-0 peer-checked:opacity-100" />
      </span>
      {label}
    </label>
  );
}
