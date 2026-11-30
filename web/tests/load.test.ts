import { expect, test } from "bun:test";
import { loadLogFromBytes } from "../src/log/load";

const golden = new Uint8Array(await Bun.file("../tests/golden/tiny-fifo-0.json.gz").arrayBuffer());

function reGzip(mutate: (j: { header: { schema_version: string } }) => void): Uint8Array {
  const json = JSON.parse(new TextDecoder().decode(Bun.gunzipSync(golden)));
  mutate(json);
  return Bun.gzipSync(new TextEncoder().encode(JSON.stringify(json)));
}

test("loads the golden log", async () => {
  const log = await loadLogFromBytes(golden);
  expect(log.header.run.policy).toBe("fifo");
  expect(log.events.length).toBeGreaterThan(0);
});

test("loads plain JSON too, in case a host already decompressed it", async () => {
  const log = await loadLogFromBytes(Bun.gunzipSync(golden));
  expect(log.header.run.seed).toBe(0);
});

test("rejects an unsupported version", async () => {
  // Review Focus 1
  await expect(loadLogFromBytes(reGzip((j) => (j.header.schema_version = "9.0.0")))).rejects.toThrow(
    "Unsupported log version 9.0.0 (viewer supports 1.x)",
  );
});

test("rejects a pre-freeze 0.x log", async () => {
  await expect(loadLogFromBytes(reGzip((j) => (j.header.schema_version = "0.1.0")))).rejects.toThrow(
    "Unsupported log version 0.1.0 (viewer supports 1.x)",
  );
});

test("rejects non-logs and truncated files", async () => {
  // Review Focus 2
  await expect(loadLogFromBytes(new Uint8Array([1, 2, 3]))).rejects.toThrow("Not a Swarmshift log");
  await expect(loadLogFromBytes(golden.slice(0, 100))).rejects.toThrow("Not a Swarmshift log");
  const notALog = Bun.gzipSync(new TextEncoder().encode('{"hello": 1}'));
  await expect(loadLogFromBytes(notALog)).rejects.toThrow("Not a Swarmshift log");
});

// Final review: version is checked before shape, and a log the replay can't build is rejected.
test("a future major with a different shape still reports its version", async () => {
  const future = Bun.gzipSync(new TextEncoder().encode(JSON.stringify({ header: { schema_version: "2.0.0" }, chunks: [] })));
  await expect(loadLogFromBytes(future)).rejects.toThrow("Unsupported log version 2.0.0 (viewer supports 1.x)");
});

test("a 1.x log missing its layout or referencing unknown nodes is not a log, not a blank page", async () => {
  const bare = Bun.gzipSync(new TextEncoder().encode(JSON.stringify({ header: { schema_version: "1.0.0" }, events: [], summary: {} })));
  await expect(loadLogFromBytes(bare)).rejects.toThrow("Not a Swarmshift log");
  const badNode = reGzip((j) => {
    (j as unknown as { events: unknown[] }).events.push({ type: "move", t: 0, t1: 1, agent: "W01", path: ["nowhere"] });
  });
  await expect(loadLogFromBytes(badNode)).rejects.toThrow("Not a Swarmshift log");
});
