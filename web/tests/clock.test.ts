import { expect, test } from "bun:test";
import { formatClock, PlaybackClock } from "../src/replay/clock";

test("formats the shift clock", () => {
  expect(formatClock("06:00", 3_600_000)).toBe("07:00:00");
  expect(formatClock("06:00", 61_500)).toBe("06:01:01");
  expect(formatClock("23:30", 3_600_000)).toBe("00:30:00");
});

test("clock advances by real time times speed only while playing", () => {
  const c = new PlaybackClock(100_000);
  c.tick(1_000);
  expect(c.tMs).toBe(0);
  c.speed = 10;
  c.playing = true;
  c.tick(500);
  expect(c.tMs).toBe(5_000);
});

test("clock clamps and stops at the end", () => {
  const c = new PlaybackClock(10_000);
  c.speed = 60;
  c.playing = true;
  c.tick(1_000);
  expect([c.tMs, c.playing]).toEqual([10_000, false]);
  c.seek(-5);
  expect(c.tMs).toBe(0);
  c.seek(99_999);
  expect(c.tMs).toBe(10_000);
});

test("two runs share one clock that runs to the longer shift", async () => {
  const { sharedClock } = await import("../src/replay/clock");
  const c = sharedClock([28_800_000, 14_400_000]);
  expect(c.durationMs).toBe(28_800_000);
  c.seek(20_000_000);
  expect(c.tMs).toBe(20_000_000);
});
