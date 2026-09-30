import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DISCLAIMER_SHORT } from "@/lib/constants";
import { createClient } from "@/lib/supabase/server";
import { POST } from "@/app/api/chat/route";

// WCHAT-001: status mapping for POST /api/chat (docs/CONTRACTS.md "Web chat").
// The Supabase server client and global fetch are mocked; nothing leaves the process.

vi.mock("@/lib/supabase/server", () => ({ createClient: vi.fn() }));

const USER_ID = "3f1c2b9a-6d4e-4f8a-9b7c-1a2b3c4d5e6f";
const fetchMock = vi.fn<typeof fetch>();

function mockSession(user: { id: string } | null) {
  const client = { auth: { getUser: vi.fn(async () => ({ data: { user }, error: null })) } };
  vi.mocked(createClient).mockResolvedValue(client as unknown as Awaited<ReturnType<typeof createClient>>);
}

function chatRequest(body: unknown, raw?: string) {
  return new NextRequest("http://localhost/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: raw ?? JSON.stringify(body),
  });
}

function upstream(status: number, body: unknown = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

beforeEach(() => {
  vi.stubEnv("CHAT_SERVICE_URL", "http://chat.test/");
  vi.stubEnv("CHAT_SERVICE_SHARED_SECRET", "shared-secret");
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(console, "error").mockImplementation(() => {});
  mockSession({ id: USER_ID });
});

afterEach(() => {
  fetchMock.mockReset();
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("POST /api/chat", () => {
  it("returns 401 without a session and never calls the chat service", async () => {
    mockSession(null);
    const res = await POST(chatRequest({ message: "What is an 8-K?" }));
    expect(res.status).toBe(401);
    expect(await res.json()).toEqual({ error: expect.stringContaining("Log in") });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("passes a successful reply through", async () => {
    fetchMock.mockResolvedValue(upstream(200, { reply: "An 8-K is a report…", disclaimer: "Custom disclaimer" }));
    const res = await POST(chatRequest({ message: "What is an 8-K?" }));
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ reply: "An 8-K is a report…", disclaimer: "Custom disclaimer" });
  });

  it("falls back to DISCLAIMER_SHORT when the service omits the disclaimer", async () => {
    fetchMock.mockResolvedValue(upstream(200, { reply: "Hi" }));
    const res = await POST(chatRequest({ message: "Hello" }));
    expect(await res.json()).toEqual({ reply: "Hi", disclaimer: DISCLAIMER_SHORT });
  });

  it("calls the chat service with the shared secret and the session user id, ignoring a body user_id", async () => {
    fetchMock.mockResolvedValue(upstream(200, { reply: "ok", disclaimer: DISCLAIMER_SHORT }));
    await POST(chatRequest({ message: "  Hello  ", user_id: "00000000-0000-4000-8000-000000000000" }));

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("http://chat.test/chat");
    expect(init?.method).toBe("POST");
    expect((init?.headers as Record<string, string>)["X-Service-Secret"]).toBe("shared-secret");
    expect(JSON.parse(String(init?.body))).toEqual({ user_id: USER_ID, message: "Hello" });
  });

  it.each([
    [403, 503, "Chat isn't available right now"],
    [404, 409, "couldn't find your profile"],
    [422, 400, "couldn't be sent"],
    [429, 429, "today's limit"],
    [500, 502, "Chat isn't available right now"],
  ])("maps chat service %i to %i", async (upstreamStatus, expectedStatus, message) => {
    fetchMock.mockResolvedValue(upstream(upstreamStatus, { detail: "nope" }));
    const res = await POST(chatRequest({ message: "Hello" }));
    expect(res.status).toBe(expectedStatus);
    expect((await res.json()).error).toContain(message);
  });

  it("returns a friendly 504 when the chat service times out", async () => {
    fetchMock.mockRejectedValue(new DOMException("The operation was aborted due to timeout", "TimeoutError"));
    const res = await POST(chatRequest({ message: "Hello" }));
    expect(res.status).toBe(504);
    const body = await res.json();
    expect(body.error).toContain("Chat isn't available right now");
    expect(body.error).toContain("Your message wasn't sent");
  });

  it("returns 503 when the chat service is unreachable", async () => {
    fetchMock.mockRejectedValue(new TypeError("fetch failed"));
    const res = await POST(chatRequest({ message: "Hello" }));
    expect(res.status).toBe(503);
  });

  it("returns 502 for a malformed success body", async () => {
    fetchMock.mockResolvedValue(upstream(200, { unexpected: true }));
    const res = await POST(chatRequest({ message: "Hello" }));
    expect(res.status).toBe(502);
  });

  it("returns 503 when the chat service isn't configured", async () => {
    vi.stubEnv("CHAT_SERVICE_SHARED_SECRET", "");
    const res = await POST(chatRequest({ message: "Hello" }));
    expect(res.status).toBe(503);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ["an empty message", { message: "   " }, undefined],
    ["a message over 2,000 characters", { message: "x".repeat(2001) }, undefined],
    ["a missing message", {}, undefined],
    ["invalid JSON", null, "{not json"],
  ])("rejects %s with 400 before calling the service", async (_label, body, raw) => {
    const res = await POST(chatRequest(body, raw));
    expect(res.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
