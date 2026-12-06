import { expect, test } from "bun:test";
import { loadModels, resolveSource } from "../src/source";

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

const run = (id: string) => ({ ...RUN, id });

test("without ?run the viewer opens peak-fifo-0 when it is there, else the first run", async () => {
  const withPeak = fakeFetch({ "/api/health": 503, "runs/index.json": [run("absent15-fifo-0"), run("peak-fifo-0")] });
  expect((await resolveSource(new URLSearchParams(""), "", withPeak)).logUrl).toBe("runs/peak-fifo-0.json.gz");
  const without = fakeFetch({ "/api/health": 503, "runs/index.json": [run("absent15-fifo-0")] });
  expect((await resolveSource(new URLSearchParams(""), "", without)).logUrl).toBe("runs/absent15-fifo-0.json.gz");
});

test("?vs names a second run to play beside the first, from the API or the static index", async () => {
  const api = fakeFetch({
    "https://api.test/api/health": { status: "ok" },
    "https://api.test/api/runs": [run("a"), run("b")],
  });
  const s = await resolveSource(new URLSearchParams("run=a&vs=b"), "https://api.test", api);
  expect([s.logUrl, s.vsUrl]).toEqual(["https://api.test/api/runs/a", "https://api.test/api/runs/b"]);
  const files = fakeFetch({ "/api/health": 503, "runs/index.json": [run("a"), run("b")] });
  const t = await resolveSource(new URLSearchParams("run=a&vs=b"), "", files);
  expect([t.logUrl, t.vsUrl, t.missing]).toEqual(["runs/a.json.gz", "runs/b.json.gz", []]);
});

test("runs asked for but not there are named, so the viewer can say so", async () => {
  const files = fakeFetch({ "/api/health": 503, "runs/index.json": [run("a")] });
  const s = await resolveSource(new URLSearchParams("run=nope&vs=gone"), "", files);
  expect([s.logUrl, s.vsUrl, s.missing]).toEqual(["runs/a.json.gz", undefined, ["nope", "gone"]]);
});

test("the models manifest comes from the API when it answers, else next to the viewer", async () => {
  const asked: string[] = [];
  const fetchFn = async (url: string) => {
    asked.push(url);
    return url.startsWith("runs/") ? new Response("nope", { status: 404 }) : Response.json({ kept: ["tuned"] });
  };
  expect(await loadModels("api", "https://api", fetchFn)).toEqual({ kept: ["tuned"] });
  expect(await loadModels("static", "", fetchFn)).toBeNull();
  expect(asked).toEqual(["https://api/api/models", "runs/models.json"]);
});
