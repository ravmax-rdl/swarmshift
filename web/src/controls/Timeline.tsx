import { useEffect } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { Kbd } from "@/components/ui/panel";
import { Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";
import { formatClock, type PlaybackClock, SPEEDS, type Speed } from "../replay/clock";
import type { Severity } from "../replay/feed";

interface Props {
  clock: PlaybackClock;
  shiftStart: string;
  playing: boolean;
  tMs: number;
  marks: (Severity | null)[];
  onChange(): void; // the clock changed: re-read it
  onSkip(direction: 1 | -1): void;
}

const MARK: Record<Severity, string> = {
  routine: "top-[3px] h-1.5 bg-viz-agent-idle",
  call: "top-px h-2.5 bg-accent",
  alert: "top-px h-2.5 bg-danger",
};

// Figma's Timeline, docked under the floor: play and skip between marked moments, the wall
// clock against the shift's end, the shift's track with its notable moments, and the speed.
// Space plays and pauses.
export function Timeline({ clock, shiftStart, playing, tMs, marks, onChange, onSkip }: Props) {
  const toggle = () => {
    if (!playing && clock.tMs >= clock.durationMs) clock.seek(0);
    clock.playing = !playing;
    onChange();
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code !== "Space" || e.repeat) return;
      const el = e.target as HTMLElement | null;
      if (el?.closest("input, select, textarea, button, [role=radio], [role=tab], a")) return;
      e.preventDefault();
      clock.playing = !clock.playing;
      if (clock.playing && clock.tMs >= clock.durationMs) clock.seek(0);
      onChange();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [clock, onChange]);
  const share = clock.durationMs > 0 ? Math.min(1, tMs / clock.durationMs) : 0;
  return (
    <div
      className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-t border-line bg-page px-3 py-2 md:h-16 md:flex-nowrap md:gap-4 md:px-4 md:py-3"
      data-testid="timeline"
    >
      <div className="flex items-center gap-1">
        <IconButton icon="skip-back" label="Previous event" tooltipSide="top" onClick={() => onSkip(-1)} />
        <IconButton icon={playing ? "pause" : "play"} label={playing ? "Pause" : "Play"} variant="secondary" tooltipSide="top" onClick={toggle} />
        <IconButton icon="skip-forward" label="Next event" tooltipSide="top" onClick={() => onSkip(1)} />
      </div>
      <p className="shrink-0 type-mono-13">
        <span className="text-fg" data-testid="clock">
          {formatClock(shiftStart, tMs)}
        </span>
        <span className="hidden text-fg-tertiary sm:inline"> / {formatClock(shiftStart, clock.durationMs)}</span>
      </p>
      <div className="relative order-last h-8 min-w-0 basis-full md:order-none md:basis-auto md:flex-1">
        <div className="absolute inset-x-0 top-3.5 h-1 rounded-[2px] bg-viz-grid" />
        <div className="absolute left-0 top-3.5 h-1 rounded-[2px] bg-viz-agent" style={{ width: `${share * 100}%` }} />
        {marks.map((m, i) =>
          m ? (
            <span
              key={i}
              aria-hidden
              className={cn("absolute w-[1.5px] rounded-[1px]", MARK[m])}
              style={{ left: `${((i + 0.5) / marks.length) * 100}%` }}
            />
          ) : null,
        )}
        <input
          type="range"
          aria-label="Time"
          min={0}
          max={clock.durationMs}
          step={1000}
          value={tMs}
          onChange={(e) => {
            clock.seek(Number(e.target.value));
            onChange();
          }}
          className="peer absolute inset-0 h-full w-full cursor-pointer opacity-0"
        />
        <span
          aria-hidden
          className="pointer-events-none absolute top-2.5 size-3 -translate-x-1/2 rounded-full border-2 border-fg bg-raised peer-focus-visible:shadow-focus"
          style={{ left: `${share * 100}%` }}
        />
      </div>
      <Segmented
        label="Speed"
        value={String(clock.speed)}
        segments={SPEEDS.map((s) => ({ value: String(s), label: `${s}×` }))}
        onChange={(v) => {
          clock.speed = Number(v) as Speed;
          onChange();
        }}
        className="ml-auto md:ml-0 [&>button]:px-2 sm:[&>button]:px-3"
      />
      <Kbd className="hidden lg:inline-flex">Space</Kbd>
    </div>
  );
}
