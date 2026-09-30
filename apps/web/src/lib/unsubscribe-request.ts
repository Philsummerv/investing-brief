// Parses POST /api/unsubscribe requests. Pure so it can be unit tested.
//
// Two callers:
//  - the /unsubscribe confirmation page: HTML form POST with a `token` field  -> redirect to a result page
//  - mail clients (RFC 8058): body `List-Unsubscribe=One-Click`, token in the query string -> plain status

export type UnsubscribeRequest = { token: string | null; oneClick: boolean };

// A multipart part named List-Unsubscribe whose value is One-Click.
const MULTIPART_ONE_CLICK_RE = /name="?List-Unsubscribe"?\s*\r?\n(?:[^\r\n]+\r?\n)*\r?\nOne-Click\s*(?:\r?\n|$)/i;

export function parseUnsubscribeRequest(url: URL, contentType: string | null, body: string): UnsubscribeRequest {
  const type = (contentType ?? "").split(";")[0].trim().toLowerCase();

  // RFC 8058 allows the one-click body as multipart/form-data or application/x-www-form-urlencoded.
  // The token is always in the query string in that case.
  if (type === "multipart/form-data") {
    return { token: url.searchParams.get("token"), oneClick: MULTIPART_ONE_CLICK_RE.test(body) };
  }

  // Form-encoded; a missing content type is accepted too, since some senders omit it.
  const form = type === "application/x-www-form-urlencoded" || type === "" ? new URLSearchParams(body) : null;

  const oneClick = form?.get("List-Unsubscribe") === "One-Click";
  const token = form?.get("token") || url.searchParams.get("token") || null;
  return { token, oneClick };
}
