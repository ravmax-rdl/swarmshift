// Asking the API for a new run: the hosted prototype's input step (spec §5.9). The API
// queues one simulation at a time; the viewer polls the job and then plays its log.

export type RunOptions = {
  scenarios: string[];
  policies: string[];
  bounds: { seed: [number, number]; orders_pct: [number, number] };
};
export type RunRequest = { scenario: string; policy: string; seed: number; orders_pct: number };
export type Job = {
  id: string;
  run_id: string;
  status: "queued" | "running" | "done" | "failed";
  error: string | null;
};

type FetchFn = (url: string, init?: RequestInit) => Promise<Response>;
type Sleep = (ms: number) => Promise<void>;
const sleepFor: Sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function fetchOptions(apiBase: string, fetchFn: FetchFn = fetch): Promise<RunOptions | null> {
  try {
    const response = await fetchFn(`${apiBase}/api/options`);
    return response.ok ? ((await response.json()) as RunOptions) : null;
  } catch {
    return null;
  }
}

async function reasonOf(response: Response): Promise<string> {
  try {
    const { detail } = (await response.json()) as { detail?: unknown };
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length) {
      // FastAPI validation errors: [{loc: ["body", "seed"], msg: "..."}]
      return detail
        .map((d: { loc?: unknown[]; msg?: string }) => `${d.loc?.at(-1) ?? "request"}: ${d.msg ?? "invalid"}`)
        .join("; ");
    }
  } catch {
    // fall through to the generic reason
  }
  return `The server refused this run (HTTP ${response.status})`;
}

export async function requestRun(apiBase: string, req: RunRequest, fetchFn: FetchFn = fetch): Promise<Job> {
  const response = await fetchFn(`${apiBase}/api/runs`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(req),
  });
  if (!response.ok) throw new Error(await reasonOf(response));
  return (await response.json()) as Job;
}

export async function waitForRun(
  apiBase: string,
  jobId: string,
  { fetchFn = fetch, sleep = sleepFor, intervalMs = 500, maxPolls = 240 }: {
    fetchFn?: FetchFn;
    sleep?: Sleep;
    intervalMs?: number;
    maxPolls?: number;
  } = {},
): Promise<string> {
  for (let poll = 1; ; poll++) {
    const response = await fetchFn(`${apiBase}/api/jobs/${encodeURIComponent(jobId)}`);
    if (!response.ok) throw new Error(`Lost track of the run (HTTP ${response.status})`);
    const job = (await response.json()) as Job;
    if (job.status === "done") return job.run_id;
    if (job.status === "failed") throw new Error(job.error ?? "The run failed");
    if (poll >= maxPolls) throw new Error("The run is still running; try again in a minute");
    await sleep(intervalMs);
  }
}

// A sleeping hosted API wakes when asked, so the viewer keeps asking for a while.
export async function waitForApi(
  apiBase: string,
  { fetchFn = fetch, sleep = sleepFor, intervalMs = 5_000, attempts = 36 }: {
    fetchFn?: FetchFn;
    sleep?: Sleep;
    intervalMs?: number;
    attempts?: number;
  } = {},
): Promise<boolean> {
  for (let attempt = 1; attempt <= attempts; attempt++) {
    try {
      const response = await fetchFn(`${apiBase}/api/health`, { signal: AbortSignal.timeout(intervalMs) });
      if (response.ok && ((await response.json()) as { status?: string }).status === "ok") return true;
    } catch {
      // asleep or unreachable: ask again
    }
    if (attempt < attempts) await sleep(intervalMs);
  }
  return false;
}
