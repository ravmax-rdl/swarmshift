// Where the viewer gets its log from, in order: ?log=URL, a reachable API, the static
// runs/index.json next to the viewer, or nothing (then the user opens a file).
import type { GridSummary } from "./grid/types";
import type { ModelsManifest } from "./panels/model";

export type RunInfo = {
  id: string;
  scenario: string;
  policy: string;
  seed: number;
  schema_version: string;
};

export type SourceKind = "url" | "api" | "static" | "none";
export interface Source {
  kind: SourceKind;
  runs: RunInfo[];
  logUrl?: string;
  runId?: string; // the run logUrl names, when it comes from a list
  vsUrl?: string; // ?vs: a second run to play beside the first
  vsId?: string;
  missing: string[]; // runs asked for by ?run or ?vs that aren't here
}

// The run the viewer opens without ?run: the busiest scenario under the baseline.
export const DEFAULT_RUN = "peak-fifo-0";

type FetchFn = (url: string, init?: RequestInit) => Promise<Response>;

async function getJson<T>(fetchFn: FetchFn, url: string, timeoutMs?: number): Promise<T | null> {
  try {
    const init = timeoutMs ? { signal: AbortSignal.timeout(timeoutMs) } : undefined;
    const response = await fetchFn(url, init);
    return response.ok ? ((await response.json()) as T) : null;
  } catch {
    return null;
  }
}

// A grid suite's summary.json: from the API when the viewer has one, else from the runs
// folder next to the viewer. null when there is none.
export async function loadSummary(
  kind: SourceKind,
  apiBase: string,
  suite: string,
  fetchFn: FetchFn = fetch,
): Promise<GridSummary | null> {
  const file = suite === "main" ? "summary.json" : `${suite}.json`;
  const url = kind === "api" ? `${apiBase}/api/summary/${encodeURIComponent(suite)}` : `runs/${file}`;
  return getJson<GridSummary>(fetchFn, url);
}

// models.json: the trained models' offline tests, tuning and verdicts, from the API or the
// runs folder next to the viewer. null when there is none.
export async function loadModels(
  kind: SourceKind,
  apiBase: string,
  fetchFn: FetchFn = fetch,
): Promise<ModelsManifest | null> {
  return getJson<ModelsManifest>(fetchFn, kind === "api" ? `${apiBase}/api/models` : "runs/models.json");
}

// Where a listed run's log is: the API's route, or the file next to the viewer.
export function runUrl(kind: SourceKind, apiBase: string, id: string): string {
  return kind === "api" ? `${apiBase}/api/runs/${encodeURIComponent(id)}` : `runs/${encodeURIComponent(id)}.json.gz`;
}

// The runs to open from a list: ?run (else the default, else the first) and ?vs.
function choose(runs: RunInfo[], params: URLSearchParams, url: (id: string) => string) {
  const wanted = params.get("run");
  const vs = params.get("vs");
  const find = (id: string | null) => (id === null ? undefined : runs.find((r) => r.id === id));
  const run = find(wanted) ?? find(DEFAULT_RUN) ?? runs[0];
  const other = find(vs);
  const missing = [wanted, vs].filter((id): id is string => id !== null && !find(id));
  return { logUrl: run && url(run.id), runId: run?.id, vsUrl: other && url(other.id), vsId: other?.id, missing };
}

export async function resolveSource(params: URLSearchParams, apiBase: string, fetchFn: FetchFn = fetch): Promise<Source> {
  const direct = params.get("log");
  if (direct) return { kind: "url", runs: [], logUrl: direct, missing: [] };

  const health = await getJson<{ status: string }>(fetchFn, `${apiBase}/api/health`, 2_000);
  if (health?.status === "ok") {
    const runs = (await getJson<RunInfo[]>(fetchFn, `${apiBase}/api/runs`)) ?? [];
    if (runs.length) {
      return { kind: "api", runs, ...choose(runs, params, (id) => runUrl("api", apiBase, id)) };
    }
  }

  const index = await getJson<RunInfo[]>(fetchFn, "runs/index.json");
  if (index && index.length) {
    return { kind: "static", runs: index, ...choose(index, params, (id) => runUrl("static", apiBase, id)) };
  }
  return { kind: "none", runs: [], missing: [] };
}
