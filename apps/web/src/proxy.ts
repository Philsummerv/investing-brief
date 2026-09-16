import type { NextRequest } from "next/server";
import { updateSession } from "@/lib/supabase/proxy";

export async function proxy(request: NextRequest) {
  return updateSession(request);
}

export const config = {
  matcher: [
    // Everything except static assets and the session-less email-link routes: /unsubscribe, /unsubscribed,
    // /api/unsubscribe and /r/ (tracked links). Mail scanners pre-fetch those links, so they must not
    // trigger an auth refresh or set cookies.
    "/((?!_next/static|_next/image|favicon.ico|unsubscribed?(?:/|$)|api/unsubscribe(?:/|$)|r/|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)",
  ],
};
