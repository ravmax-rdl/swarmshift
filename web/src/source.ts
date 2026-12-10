// Where the viewer gets its log from, in order: ?log=URL, a reachable API, the static
// runs/index.json next to the viewer, or nothing (then the user opens a file).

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
}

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

const pick = (runs: RunInfo[], wanted: string | null): RunInfo | undefined =>
  runs.find((r) => r.id === wanted) ?? runs[0];

export async function resolveSource(params: URLSearchParams, apiBase: string, fetchFn: FetchFn = fetch): Promise<Source> {
  const direct = params.get("log");
  if (direct) return { kind: "url", runs: [], logUrl: direct };

  const health = await getJson<{ status: string }>(fetchFn, `${apiBase}/api/health`, 2_000);
  if (health?.status === "ok") {
    const runs = (await getJson<RunInfo[]>(fetchFn, `${apiBase}/api/runs`)) ?? [];
    const run = pick(runs, params.get("run"));
    if (run) return { kind: "api", runs, logUrl: `${apiBase}/api/runs/${encodeURIComponent(run.id)}` };
  }

  const index = await getJson<RunInfo[]>(fetchFn, "runs/index.json");
  if (index && index.length) {
    const run = pick(index, params.get("run"));
    return { kind: "static", runs: index, logUrl: `runs/${encodeURIComponent(run!.id)}.json.gz` };
  }
  return { kind: "none", runs: [] };
}
