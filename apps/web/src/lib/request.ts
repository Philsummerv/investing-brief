import "server-only";
import { headers } from "next/headers";

// Control characters (browsers strip tab/newline from URLs, so "/\t/evil.com" becomes "//evil.com") and backslashes
// (treated as "/" by browsers) are never allowed, raw or percent-encoded.
function unsafe(value: string): boolean {
  for (const ch of value) {
    const code = ch.charCodeAt(0);
    if (code < 0x20 || code === 0x7f || ch === "\\") return true;
  }
  return false;
}

function decoded(value: string): string | null {
  try {
    return decodeURIComponent(value);
  } catch {
    return null;
  }
}

/**
 * Only allow same-origin relative paths as post-login redirects (QA S1, open redirect). The value must start with a
 * single "/", contain no control characters or backslashes (raw or percent-encoded), and resolve to our own origin.
 * Returns the normalised path, query and fragment, or `fallback`.
 */
export function safeNextPath(next: unknown, fallback = "/dashboard"): string {
  if (typeof next !== "string" || !next.startsWith("/")) return fallback;
  const plain = decoded(next);
  if (plain === null || unsafe(next) || unsafe(plain)) return fallback;
  if (next.startsWith("//") || plain.startsWith("//")) return fallback;
  let url: URL;
  try {
    url = new URL(next, "http://x");
  } catch {
    return fallback;
  }
  if (url.origin !== "http://x") return fallback;
  // Dot-segment normalisation can turn "/.//evil.com" or "/a/..//evil.com" into "//evil.com", which a browser opens
  // as another host, so check the result again after normalising.
  const result = `${url.pathname}${url.search}${url.hash}`;
  if (result.startsWith("//") || result.startsWith("/\\")) return fallback;
  return result;
}

/** Client IP and user agent for consent records. */
export async function requestMeta(): Promise<{ ip: string | null; user_agent: string | null }> {
  const h = await headers();
  const forwarded = h.get("x-forwarded-for")?.split(",")[0]?.trim();
  return {
    ip: forwarded || h.get("x-real-ip") || null,
    user_agent: h.get("user-agent")?.slice(0, 500) ?? null,
  };
}
