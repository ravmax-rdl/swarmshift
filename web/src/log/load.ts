// Load an event log from bytes or a URL. Accepts gzip (the normal case) or plain JSON,
// in case a host has already decompressed the file on the way.
import { buildTimeline } from "../replay/timeline";
import type { RunLog } from "./types";

export const SUPPORTED_MAJOR = 1;

export class LogLoadError extends Error {
  override name = "LogLoadError";
}

const NOT_A_LOG = "Not a Swarmshift log";

async function gunzip(bytes: Uint8Array): Promise<Uint8Array> {
  const stream = new Blob([bytes as BlobPart]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;

// The version is read first, so a future major with a different shape still says so.
function versionOf(raw: unknown): string | null {
  if (!isObject(raw) || !isObject(raw.header)) return null;
  return typeof raw.header.schema_version === "string" ? raw.header.schema_version : null;
}

function looksLikeLog(raw: unknown): raw is RunLog {
  if (!isObject(raw) || !isObject(raw.header) || !isObject(raw.header.layout)) return false;
  const { header } = raw;
  return (
    typeof header.shift_start === "string" &&
    typeof header.shift_ms === "number" &&
    Array.isArray(header.agents) &&
    Array.isArray((header.layout as Record<string, unknown>).nodes) &&
    Array.isArray(raw.events) &&
    isObject(raw.summary)
  );
}

// A log the replay can't index (e.g. a move to an unknown node) would otherwise throw
// during render and blank the page, so it is rejected here instead.
function replayable(log: RunLog): boolean {
  try {
    buildTimeline(log);
    return true;
  } catch {
    return false;
  }
}

export async function loadLogFromBytes(bytes: Uint8Array): Promise<RunLog> {
  let raw: unknown;
  try {
    const isGzip = bytes[0] === 0x1f && bytes[1] === 0x8b;
    const data = isGzip ? await gunzip(bytes) : bytes;
    raw = JSON.parse(new TextDecoder().decode(data));
  } catch {
    throw new LogLoadError(NOT_A_LOG);
  }
  const version = versionOf(raw);
  if (version === null) throw new LogLoadError(NOT_A_LOG);
  if (Number(version.split(".")[0]) !== SUPPORTED_MAJOR) {
    throw new LogLoadError(
      `Unsupported log version ${version} (viewer supports ${SUPPORTED_MAJOR}.x)`,
    );
  }
  if (!looksLikeLog(raw) || !replayable(raw)) throw new LogLoadError(NOT_A_LOG);
  return raw;
}

export async function loadLogFromUrl(url: string): Promise<RunLog> {
  const response = await fetch(url);
  if (!response.ok) throw new LogLoadError(`Could not load ${url} (HTTP ${response.status})`);
  return loadLogFromBytes(new Uint8Array(await response.arrayBuffer()));
}
