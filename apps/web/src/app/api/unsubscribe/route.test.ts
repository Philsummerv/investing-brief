import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { EMAIL_UNSUBSCRIBE_TEXT } from "@/lib/constants";
import { createAdminClient } from "@/lib/supabase/admin";
import { signToken } from "@/lib/unsubscribe-token";
import { fakeAdmin, type FakeAdminOptions } from "@/test/fake-admin";
import { GET, POST } from "@/app/api/unsubscribe/route";

// UNSUB-001: POST /api/unsubscribe acts; GET never changes state (docs/CONTRACTS.md "Unsubscribe token").

vi.mock("@/lib/supabase/admin", () => ({ createAdminClient: vi.fn() }));

const SECRET = "test-secret";
const USER_ID = "3f1c2b9a-6d4e-4f8a-9b7c-1a2b3c4d5e6f";
const TOKEN = signToken(USER_ID, SECRET);
const FORM = "application/x-www-form-urlencoded";

function useAdmin(options: FakeAdminOptions) {
  const fake = fakeAdmin(options);
  vi.mocked(createAdminClient).mockReturnValue(fake.client as unknown as ReturnType<typeof createAdminClient>);
  return fake;
}

function post(path: string, body: string, contentType: string | null = FORM) {
  return new NextRequest(`http://localhost${path}`, {
    method: "POST",
    headers: {
      ...(contentType ? { "Content-Type": contentType } : {}),
      "User-Agent": "vitest",
      "X-Forwarded-For": "203.0.113.7, 10.0.0.1",
    },
    // A string body would get an implicit "text/plain" content type; an untyped Blob sends none.
    body: contentType ? body : new Blob([body]),
  });
}

/** Path + query of a redirect's Location header. */
function location(res: Response): string {
  const url = new URL(res.headers.get("location") ?? "", "http://localhost");
  return `${url.pathname}${url.search}`;
}

beforeEach(() => {
  vi.stubEnv("UNSUBSCRIBE_SIGNING_SECRET", SECRET);
  vi.spyOn(console, "error").mockImplementation(() => {});
});

afterEach(() => {
  vi.mocked(createAdminClient).mockReset();
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe("POST /api/unsubscribe (confirmation page form)", () => {
  it("unsubscribes a valid token: consent row first, then the profile flag", async () => {
    const fake = useAdmin({ profile: { email: "Jane.Doe@Example.com", email_unsubscribed: false } });
    const res = await POST(post("/api/unsubscribe", `token=${encodeURIComponent(TOKEN)}`));

    expect(res.status).toBe(303);
    expect(location(res)).toBe("/unsubscribed?status=success");
    expect(fake.inserts).toEqual([
      {
        table: "consents",
        row: expect.objectContaining({
          user_id: USER_ID,
          type: "email_unsubscribe",
          consent_text: EMAIL_UNSUBSCRIBE_TEXT,
          channel_address: "jane.doe@example.com",
          ip: "203.0.113.7",
          user_agent: "vitest",
        }),
      },
    ]);
    expect(fake.updates).toEqual([
      { table: "profiles", values: { email_unsubscribed: true }, filter: ["user_id", USER_ID] },
    ]);
  });

  it("accepts the token from the query string too", async () => {
    const fake = useAdmin({ profile: { email: "a@example.com", email_unsubscribed: false } });
    const res = await POST(post(`/api/unsubscribe?token=${encodeURIComponent(TOKEN)}`, ""));
    expect(location(res)).toBe("/unsubscribed?status=success");
    expect(fake.updates).toHaveLength(1);
  });

  it("is idempotent: an already-unsubscribed user gets success with no new writes", async () => {
    const fake = useAdmin({ profile: { email: "a@example.com", email_unsubscribed: true } });
    const res = await POST(post("/api/unsubscribe", `token=${encodeURIComponent(TOKEN)}`));
    expect(location(res)).toBe("/unsubscribed?status=success");
    expect(fake.inserts).toEqual([]);
    expect(fake.updates).toEqual([]);
  });

  it("rejects a bad signature without touching the database", async () => {
    const forged = signToken(USER_ID, "wrong-secret");
    const res = await POST(post("/api/unsubscribe", `token=${encodeURIComponent(forged)}`));
    expect(location(res)).toBe("/unsubscribed?status=invalid");
    expect(createAdminClient).not.toHaveBeenCalled();
  });

  it.each([
    ["malformed base64", `%%%%.${TOKEN.split(".")[1]}`],
    ["base64 that isn't a user id", `${Buffer.from("not-a-uuid").toString("base64url")}.${TOKEN.split(".")[1]}`],
    ["a truncated signature", TOKEN.slice(0, -4)],
    ["no signature", TOKEN.split(".")[0]],
  ])("rejects %s", async (_label, token) => {
    const res = await POST(post("/api/unsubscribe", `token=${encodeURIComponent(token)}`));
    expect(location(res)).toBe("/unsubscribed?status=invalid");
    expect(createAdminClient).not.toHaveBeenCalled();
  });

  it("treats a missing token as invalid", async () => {
    const res = await POST(post("/api/unsubscribe", ""));
    expect(location(res)).toBe("/unsubscribed?status=invalid");
  });

  it("treats a valid token for a deleted profile as invalid", async () => {
    const fake = useAdmin({ profile: null });
    const res = await POST(post("/api/unsubscribe", `token=${encodeURIComponent(TOKEN)}`));
    expect(location(res)).toBe("/unsubscribed?status=invalid");
    expect(fake.inserts).toEqual([]);
  });

  it("on a database error, returns to the confirm page with the token and error=1", async () => {
    const fake = useAdmin({
      profile: { email: "a@example.com", email_unsubscribed: false },
      insertError: { message: "boom" },
    });
    const res = await POST(post("/api/unsubscribe", `token=${encodeURIComponent(TOKEN)}`));
    expect(res.status).toBe(303);
    const url = new URL(res.headers.get("location") ?? "");
    expect(url.pathname).toBe("/unsubscribe");
    expect(url.searchParams.get("token")).toBe(TOKEN);
    expect(url.searchParams.get("error")).toBe("1");
    // The profile flag is not set when the consent row couldn't be written.
    expect(fake.updates).toEqual([]);
  });

  it("reports an error when the signing secret isn't configured", async () => {
    vi.stubEnv("UNSUBSCRIBE_SIGNING_SECRET", "");
    const res = await POST(post("/api/unsubscribe", `token=${encodeURIComponent(TOKEN)}`));
    expect(location(res)).toBe(`/unsubscribe?token=${encodeURIComponent(TOKEN)}&error=1`);
  });
});

describe("POST /api/unsubscribe (RFC 8058 one-click)", () => {
  const oneClickBody = "List-Unsubscribe=One-Click";

  it("unsubscribes with the token in the query string and returns 200 (no redirect)", async () => {
    const fake = useAdmin({ profile: { email: "a@example.com", email_unsubscribed: false } });
    const res = await POST(post(`/api/unsubscribe?token=${encodeURIComponent(TOKEN)}`, oneClickBody));
    expect(res.status).toBe(200);
    expect(res.headers.get("location")).toBeNull();
    expect(await res.text()).toBe("success");
    expect(fake.updates).toEqual([
      { table: "profiles", values: { email_unsubscribed: true }, filter: ["user_id", USER_ID] },
    ]);
  });

  it("accepts a charset parameter and a missing content type", async () => {
    useAdmin({ profile: { email: "a@example.com", email_unsubscribed: false } });
    const withCharset = await POST(
      post(`/api/unsubscribe?token=${encodeURIComponent(TOKEN)}`, oneClickBody, `${FORM}; charset=utf-8`),
    );
    expect(withCharset.status).toBe(200);

    useAdmin({ profile: { email: "a@example.com", email_unsubscribed: false } });
    const noType = await POST(post(`/api/unsubscribe?token=${encodeURIComponent(TOKEN)}`, oneClickBody, null));
    expect(noType.status).toBe(200);
  });

  it("accepts a multipart/form-data one-click body", async () => {
    const fake = useAdmin({ profile: { email: "a@example.com", email_unsubscribed: false } });
    const boundary = "xYz123";
    const body = `--${boundary}\r\nContent-Disposition: form-data; name="List-Unsubscribe"\r\n\r\nOne-Click\r\n--${boundary}--\r\n`;
    const res = await POST(
      post(`/api/unsubscribe?token=${encodeURIComponent(TOKEN)}`, body, `multipart/form-data; boundary=${boundary}`),
    );
    expect(res.status).toBe(200);
    expect(fake.updates).toHaveLength(1);
  });

  it("returns 400 for a bad token", async () => {
    const res = await POST(post("/api/unsubscribe?token=bad", oneClickBody));
    expect(res.status).toBe(400);
    expect(await res.text()).toBe("invalid");
    expect(createAdminClient).not.toHaveBeenCalled();
  });

  it("returns 500 on a database error", async () => {
    useAdmin({ profile: { email: "a@example.com", email_unsubscribed: false }, updateError: { message: "boom" } });
    const res = await POST(post(`/api/unsubscribe?token=${encodeURIComponent(TOKEN)}`, oneClickBody));
    expect(res.status).toBe(500);
  });
});

describe("GET /api/unsubscribe", () => {
  it("redirects to the confirmation page without reading or writing anything", async () => {
    const req = new NextRequest(`http://localhost/api/unsubscribe?token=${encodeURIComponent(TOKEN)}`);
    const res = await GET(req);
    expect(res.status).toBe(303);
    const url = new URL(res.headers.get("location") ?? "");
    expect(url.pathname).toBe("/unsubscribe");
    expect(url.searchParams.get("token")).toBe(TOKEN);
    expect(createAdminClient).not.toHaveBeenCalled();
  });

  it("redirects to the confirmation page without a token", async () => {
    const res = await GET(new NextRequest("http://localhost/api/unsubscribe"));
    expect(res.status).toBe(303);
    expect(location(res)).toBe("/unsubscribe");
  });
});
