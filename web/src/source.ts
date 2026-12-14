// Where the viewer gets its log from, in order: ?log=URL, a reachable API, the static
// runs/index.json next to the viewer, or nothing (then the user opens a file). With the API
// up, the static runs are listed too: the hosted API keeps only the runs people ask for, and
// the deploy's precomputed grid, its summaries and the director's runs are files on Pages.
import type { GridSummary } from "./grid/types";
import type { ModelsManifest } from "./panels/model";

export type RunInfo = {
  id: string;
  scenario: string;
  policy: string;
  seed: number;
  schema_version: string;
  url?: string; // where its log is, when the list says so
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

// The API's file when it has one, else the one next to the viewer.
async function apiThenStatic<T>(kind: SourceKind, api: string, file: string, fetchFn: FetchFn): Promise<T | null> {
  return (kind === "api" ? await getJson<T>(fetchFn, api) : null) ?? getJson<T>(fetchFn, file);
}

// A grid suite's summary.json: from the API when it has one, else from the runs folder next
// to the viewer. null when there is none.
export async function loadSummary(
  kind: SourceKind,
  apiBase: string,
  suite: string,
  fetchFn: FetchFn = fetch,
): Promise<GridSummary | null> {
  const file = suite === "main" ? "summary.json" : `${suite}.json`;
  return apiThenStatic(kind, `${apiBase}/api/summary/${encodeURIComponent(suite)}`, `runs/${file}`, fetchFn);
}

// models.json: the trained models' offline tests, tuning and verdicts, from the API when it
// has them, else the runs folder next to the viewer. null when there is none.
export async function loadModels(
  kind: SourceKind,
  apiBase: string,
  fetchFn: FetchFn = fetch,
): Promise<ModelsManifest | null> {
  return apiThenStatic(kind, `${apiBase}/api/models`, "runs/models.json", fetchFn);
}

// Where a run's log is, by where its list came from: the API's route, or the file next to
// the viewer.
export function runUrl(kind: SourceKind, apiBase: string, id: string): string {
  return kind === "api" ? `${apiBase}/api/runs/${encodeURIComponent(id)}` : `runs/${encodeURIComponent(id)}.json.gz`;
}

// Where a run's log is: the address its list gave, else the source's own (a run made after
// the list was read is the API's).
export function logUrl(source: Pick<Source, "kind" | "runs">, apiBase: string, id: string): string {
  return source.runs.find((r) => r.id === id)?.url ?? runUrl(source.kind, apiBase, id);
}

const at = (kind: SourceKind, apiBase: string) => (r: RunInfo) => ({ ...r, url: runUrl(kind, apiBase, r.id) });

// The runs to open from a list: ?run (else the default, else the first) and ?vs.
function choose(runs: RunInfo[], params: URLSearchParams) {
  const url = (id: string) => runs.find((r) => r.id === id)!.url!;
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
  const up = health?.status === "ok";
  const [served, index] = await Promise.all([
    up ? getJson<RunInfo[]>(fetchFn, `${apiBase}/api/runs`) : null,
    getJson<RunInfo[]>(fetchFn, "runs/index.json"),
  ]);
  // A run in both is played from the file: the same run, from the CDN.
  const files = (index ?? []).map(at("static", apiBase));
  const listed = new Set(files.map((r) => r.id));
  const fromApi = (served ?? []).filter((r) => !listed.has(r.id)).map(at("api", apiBase));
  const runs = [...files, ...fromApi];
  if (!runs.length) return { kind: "none", runs: [], missing: [] };
  return { kind: up && served?.length ? "api" : "static", runs, ...choose(runs, params) };
}
