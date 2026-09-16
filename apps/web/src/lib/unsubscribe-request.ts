// Parses POST /api/unsubscribe requests. Pure so it can be unit tested.
//
// Two callers:
//  - the /unsubscribe confirmation page: HTML form POST with a `token` field  -> redirect to a result page
//  - mail clients (RFC 8058): body `List-Unsubscribe=One-Click`, token in the query string -> plain status

export type UnsubscribeRequest = { token: string | null; oneClick: boolean };

export function parseUnsubscribeRequest(url: URL, contentType: string | null, body: string): UnsubscribeRequest {
  const type = (contentType ?? "").split(";")[0].trim().toLowerCase();
  // RFC 8058 bodies are form-encoded; accept a missing content type too, since some senders omit it.
  const form = type === "application/x-www-form-urlencoded" || type === "" ? new URLSearchParams(body) : null;

  const oneClick = form?.get("List-Unsubscribe") === "One-Click";
  const token = form?.get("token") || url.searchParams.get("token") || null;
  return { token, oneClick };
}
