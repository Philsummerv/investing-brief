import { NextResponse, type NextRequest } from "next/server";
import { z } from "zod";
import { MAX_CHAT_MESSAGE_LENGTH, type ChatApiResponse } from "@/lib/chat";
import { DISCLAIMER_SHORT } from "@/lib/constants";
import { createClient } from "@/lib/supabase/server";

// Browser -> POST /api/chat -> chat service POST ${CHAT_SERVICE_URL}/chat (docs/CONTRACTS.md, "Web chat").

// The chat service runs a tool loop; replies commonly take 10-40s.
const TIMEOUT_MS = 90_000;
export const maxDuration = 120;

const requestSchema = z.object({
  message: z.string().trim().min(1, "Message is empty").max(MAX_CHAT_MESSAGE_LENGTH, "Message is too long"),
});

const upstreamSchema = z.object({
  reply: z.string(),
  disclaimer: z.string().nullish(),
});

const unavailable = (status = 503) =>
  NextResponse.json<ChatApiResponse>(
    {
      error:
        "Chat isn't available right now. Your message wasn't sent. It's still in the box so you can try again in a few minutes. Your brief isn't affected.",
    },
    { status },
  );

export async function POST(request: NextRequest) {
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();
  if (!user) {
    return NextResponse.json<ChatApiResponse>(
      { error: "Your session ended. Log in to continue. We've kept your draft." },
      { status: 401 },
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json<ChatApiResponse>({ error: "Invalid request body." }, { status: 400 });
  }
  const parsed = requestSchema.safeParse(body);
  if (!parsed.success) {
    return NextResponse.json<ChatApiResponse>({ error: parsed.error.issues[0].message }, { status: 400 });
  }

  const baseUrl = process.env.CHAT_SERVICE_URL;
  const secret = process.env.CHAT_SERVICE_SHARED_SECRET;
  if (!baseUrl || !secret) {
    console.error("api/chat: CHAT_SERVICE_URL or CHAT_SERVICE_SHARED_SECRET is not configured");
    return unavailable();
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${baseUrl.replace(/\/$/, "")}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Service-Secret": secret },
      body: JSON.stringify({ user_id: user.id, message: parsed.data.message }),
      signal: AbortSignal.timeout(TIMEOUT_MS),
      cache: "no-store",
    });
  } catch (err) {
    console.error("api/chat: chat service unreachable", err);
    return unavailable(err instanceof Error && err.name === "TimeoutError" ? 504 : 503);
  }

  // The daily cap arrives as a normal 200 reply from the chat service; 429 is only a fallback.
  if (upstream.status === 429) {
    return NextResponse.json<ChatApiResponse>(
      { error: "You've reached today's limit of 30 questions. Chat will be available again tomorrow." },
      { status: 429 },
    );
  }
  if (upstream.status === 404) {
    return NextResponse.json<ChatApiResponse>(
      { error: "We couldn't find your profile. Please finish setting up your account first." },
      { status: 409 },
    );
  }
  if (upstream.status === 422) {
    return NextResponse.json<ChatApiResponse>({ error: "That message couldn't be sent. Please rephrase it." }, { status: 400 });
  }
  if (upstream.status === 403) {
    console.error("api/chat: chat service rejected CHAT_SERVICE_SHARED_SECRET");
    return unavailable();
  }
  if (!upstream.ok) {
    console.error("api/chat: chat service returned", upstream.status);
    return unavailable(502);
  }

  const json = upstreamSchema.safeParse(await upstream.json().catch(() => null));
  if (!json.success) {
    console.error("api/chat: unexpected chat service response");
    return unavailable(502);
  }

  return NextResponse.json<ChatApiResponse>({
    reply: json.data.reply,
    disclaimer: json.data.disclaimer || DISCLAIMER_SHORT,
  });
}
