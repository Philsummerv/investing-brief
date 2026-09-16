import { NextResponse, type NextRequest } from "next/server";
import { EMAIL_UNSUBSCRIBE_TEXT, TERMS_VERSION } from "@/lib/constants";
import { createAdminClient } from "@/lib/supabase/admin";
import { verifyUnsubscribeToken } from "@/lib/unsubscribe";
import { parseUnsubscribeRequest } from "@/lib/unsubscribe-request";

// docs/CONTRACTS.md, "Unsubscribe token": GET never changes state, POST acts.
// No session required; the HMAC token proves the link came from us.

type Outcome = "success" | "invalid" | "error";

async function unsubscribe(token: string | null, request: NextRequest): Promise<Outcome> {
  let userId: string | null;
  try {
    userId = verifyUnsubscribeToken(token);
  } catch (err) {
    console.error("api/unsubscribe: misconfigured", err);
    return "error";
  }
  if (!userId) return "invalid";

  try {
    const admin = createAdminClient();
    const { data: profile, error: readError } = await admin
      .from("profiles")
      .select("email,email_unsubscribed")
      .eq("user_id", userId)
      .maybeSingle();
    if (readError) throw readError;
    if (!profile) return "invalid";
    if (profile.email_unsubscribed) return "success"; // idempotent: no duplicate consent rows

    // Record first, so a retry after a failed update still leaves an audit row.
    const { error: consentError } = await admin.from("consents").insert({
      user_id: userId,
      type: "email_unsubscribe",
      consent_text: EMAIL_UNSUBSCRIBE_TEXT,
      version: TERMS_VERSION,
      channel_address: profile.email?.toLowerCase() ?? null,
      ip: request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || request.headers.get("x-real-ip"),
      user_agent: request.headers.get("user-agent")?.slice(0, 500) ?? null,
    });
    if (consentError) throw consentError;

    const { error: updateError } = await admin
      .from("profiles")
      .update({ email_unsubscribed: true })
      .eq("user_id", userId);
    if (updateError) throw updateError;
    return "success";
  } catch (err) {
    console.error("api/unsubscribe: failed", err);
    return "error";
  }
}

export async function POST(request: NextRequest) {
  const body = await request.text().catch(() => "");
  const { token, oneClick } = parseUnsubscribeRequest(
    request.nextUrl,
    request.headers.get("content-type"),
    body,
  );
  const outcome = await unsubscribe(token, request);

  if (oneClick) {
    // RFC 8058: mail clients only look at the status code.
    const status = outcome === "success" ? 200 : outcome === "invalid" ? 400 : 500;
    return new NextResponse(outcome, { status, headers: { "Content-Type": "text/plain" } });
  }
  if (outcome === "error" && token) {
    // Back to the confirmation page with an error and a Try again button (spec §3.6).
    const url = new URL("/unsubscribe", request.url);
    url.searchParams.set("token", token);
    url.searchParams.set("error", "1");
    return NextResponse.redirect(url, 303);
  }
  return NextResponse.redirect(new URL(`/unsubscribed?status=${outcome}`, request.url), 303);
}

/** GET must not change state (link scanners pre-fetch URLs); send people to the confirmation page. */
export async function GET(request: NextRequest) {
  const url = new URL("/unsubscribe", request.url);
  const token = request.nextUrl.searchParams.get("token");
  if (token) url.searchParams.set("token", token);
  return NextResponse.redirect(url, 303);
}
