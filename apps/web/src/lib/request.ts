import "server-only";
import { headers } from "next/headers";

/** Only allow same-origin relative paths as post-login redirects. */
export function safeNextPath(next: unknown, fallback = "/dashboard"): string {
  if (typeof next !== "string") return fallback;
  if (!next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  return next;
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
