import { Button } from "@/components/ui/button";
import { type PlaybackClock, SPEEDS, type Speed } from "../replay/clock";

interface Props {
  clock: PlaybackClock;
  playing: boolean;
  tMs: number;
  onChange(): void;
}

export function Playback({ clock, playing, tMs, onChange }: Props) {
  return (
    <div className="mt-2.5 flex items-center gap-3">
      <Button
        type="button"
        className="w-16"
        onClick={() => {
          if (!playing && clock.tMs >= clock.durationMs) clock.seek(0);
          clock.playing = !playing;
          onChange();
        }}
      >
        {playing ? "Pause" : "Play"}
      </Button>
      <select
        aria-label="Speed"
        value={clock.speed}
        onChange={(e) => {
          clock.speed = Number(e.target.value) as Speed;
          onChange();
        }}
      >
        {SPEEDS.map((s) => (
          <option key={s} value={s}>
            {s}×
          </option>
        ))}
      </select>
      <input
        type="range"
        aria-label="Time"
        className="flex-1"
        min={0}
        max={clock.durationMs}
        step={1000}
        value={tMs}
        onChange={(e) => {
          clock.seek(Number(e.target.value));
          onChange();
        }}
      />
    </div>
  );
}
