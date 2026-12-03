import { expect, test } from "bun:test";
import { resolveSource } from "../src/source";

type Reply = number | unknown;
function fakeFetch(routes: Record<string, Reply>) {
  return async (url: string): Promise<Response> => {
    const reply = routes[url];
    if (reply === undefined) return new Response("not found", { status: 404 });
    if (typeof reply === "number") return new Response("", { status: reply });
    return new Response(JSON.stringify(reply), { status: 200 });
  };
}
const RUN = { id: "tiny-fifo-0", scenario: "tiny", policy: "fifo", seed: 0, schema_version: "0.1.0" };

test("source prefers ?log", async () => {
  const s = await resolveSource(new URLSearchParams("log=/x.json.gz"), "", fakeFetch({}));
  expect([s.kind, s.logUrl]).toEqual(["url", "/x.json.gz"]);
});

test("source uses the API when it answers, honouring ?run", async () => {
  const fetchFn = fakeFetch({
    "https://api.test/api/health": { status: "ok" },
    "https://api.test/api/runs": [RUN, { ...RUN, id: "b" }],
  });
  const s = await resolveSource(new URLSearchParams("run=b"), "https://api.test", fetchFn);
  expect([s.kind, s.logUrl, s.runs.length]).toEqual(["api", "https://api.test/api/runs/b", 2]);
});

test("source falls back from API to static index", async () => {
  const fetchFn = fakeFetch({ "/api/health": 503, "runs/index.json": [RUN] });
  const s = await resolveSource(new URLSearchParams(""), "", fetchFn);
  expect([s.kind, s.logUrl]).toEqual(["static", "runs/tiny-fifo-0.json.gz"]);
});

test("source survives a fetch that throws and ends at none", async () => {
  const fetchFn = async (): Promise<Response> => {
    throw new TypeError("network down");
  };
  const s = await resolveSource(new URLSearchParams(""), "", fetchFn);
  expect([s.kind, s.runs]).toEqual(["none", []]);
});
