// The playback clock: simulated milliseconds since shift start, advanced by real time.

export type Speed = 1 | 10 | 60 | 120;
export const SPEEDS: Speed[] = [1, 10, 60, 120];

export function formatClock(shiftStart: string, tMs: number): string {
  const [h, m] = shiftStart.split(":").map(Number);
  const total = Math.floor(((h ?? 0) * 3600 + (m ?? 0) * 60) + tMs / 1000);
  const wrapped = ((total % 86_400) + 86_400) % 86_400;
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(Math.floor(wrapped / 3600))}:${pad(Math.floor((wrapped % 3600) / 60))}:${pad(wrapped % 60)}`;
}

export class PlaybackClock {
  speed: Speed = 60;
  playing = false;
  tMs = 0;

  constructor(readonly durationMs: number) {}

  tick(realDtMs: number): void {
    if (!this.playing) return;
    this.tMs = Math.min(this.durationMs, this.tMs + realDtMs * this.speed);
    if (this.tMs >= this.durationMs) this.playing = false;
  }

  seek(tMs: number): void {
    this.tMs = Math.min(this.durationMs, Math.max(0, tMs));
  }
}

// One clock for runs played side by side: it runs to the longest shift, and a shorter run
// holds its last frame.
export function sharedClock(durationsMs: number[]): PlaybackClock {
  return new PlaybackClock(Math.max(0, ...durationsMs));
}
