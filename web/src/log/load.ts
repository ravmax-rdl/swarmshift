// Load an event log from bytes or a URL. Accepts gzip (the normal case) or plain JSON,
// in case a host has already decompressed the file on the way.
import type { RunLog } from "./types";

export const SUPPORTED_MAJOR = 0;

export class LogLoadError extends Error {
  override name = "LogLoadError";
}

const NOT_A_LOG = "Not a Swarmshift log";

async function gunzip(bytes: Uint8Array): Promise<Uint8Array> {
  const stream = new Blob([bytes as BlobPart]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Uint8Array(await new Response(stream).arrayBuffer());
}

function looksLikeLog(raw: unknown): raw is RunLog {
  if (typeof raw !== "object" || raw === null) return false;
  const r = raw as Record<string, unknown>;
  const header = r.header as Record<string, unknown> | undefined;
  return (
    typeof header === "object" &&
    header !== null &&
    typeof header.schema_version === "string" &&
    Array.isArray(r.events) &&
    typeof r.summary === "object"
  );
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
  if (!looksLikeLog(raw)) throw new LogLoadError(NOT_A_LOG);
  const version = raw.header.schema_version;
  if (Number(version.split(".")[0]) !== SUPPORTED_MAJOR) {
    throw new LogLoadError(
      `Unsupported log version ${version} (viewer supports ${SUPPORTED_MAJOR}.x)`,
    );
  }
  return raw;
}

export async function loadLogFromUrl(url: string): Promise<RunLog> {
  const response = await fetch(url);
  if (!response.ok) throw new LogLoadError(`Could not load ${url} (HTTP ${response.status})`);
  return loadLogFromBytes(new Uint8Array(await response.arrayBuffer()));
}
