import { cn } from "@/lib/utils";

// The Figma file's 28 line icons (Components → Icons), drawn on a 16 px grid with a 1.5 px
// stroke. They are inlined so the stroke follows the text colour, as the file's notes ask.
const files = import.meta.glob<string>("../../assets/icons/*.svg", { query: "?raw", import: "default", eager: true });

const ICONS: Record<string, string> = Object.fromEntries(
  Object.entries(files).map(([path, svg]) => [
    path.slice(path.lastIndexOf("/") + 1, -4),
    svg.replaceAll('stroke="#0A0A0A"', 'stroke="currentColor"'),
  ]),
);

export type IconName =
  | "play"
  | "pause"
  | "skip-back"
  | "skip-forward"
  | "chevron-down"
  | "chevron-right"
  | "search"
  | "plus"
  | "x"
  | "check"
  | "alert"
  | "info"
  | "sliders"
  | "sun"
  | "moon"
  | "clock"
  | "truck"
  | "worker"
  | "box"
  | "gate"
  | "activity"
  | "more"
  | "trend-up"
  | "trend-down"
  | "map"
  | "layers"
  | "list"
  | "filter";

interface Props {
  name: IconName;
  size?: number;
  className?: string;
  label?: string; // set when the icon alone carries meaning
}

export function Icon({ name, size = 16, className, label }: Props) {
  return (
    <span
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={cn("inline-block shrink-0 [&>svg]:size-full", className)}
      style={{ width: size, height: size }}
      dangerouslySetInnerHTML={{ __html: ICONS[name] ?? "" }}
    />
  );
}
