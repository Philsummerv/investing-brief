import { createHmac, timingSafeEqual } from "node:crypto";

// Token format (docs/CONTRACTS.md, "Unsubscribe token"):
//   base64url(user_id) + "." + hex(HMAC_SHA256(UNSUBSCRIBE_SIGNING_SECRET, user_id))
// Pure functions taking the secret explicitly so they can be unit tested.

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function hmacHex(secret: string, userId: string): string {
  return createHmac("sha256", secret).update(userId, "utf8").digest("hex");
}

export function signToken(userId: string, secret: string): string {
  if (!secret) throw new Error("Unsubscribe signing secret is empty");
  const encoded = Buffer.from(userId, "utf8").toString("base64url");
  return `${encoded}.${hmacHex(secret, userId)}`;
}

/** Returns the user id if the token is authentic, otherwise null. Constant-time signature compare. */
export function verifyToken(token: string | null | undefined, secret: string): string | null {
  if (!token || !secret) return null;
  const dot = token.indexOf(".");
  if (dot <= 0 || dot !== token.lastIndexOf(".")) return null;

  const encoded = token.slice(0, dot);
  const signature = token.slice(dot + 1).toLowerCase();
  if (!/^[A-Za-z0-9_-]+={0,2}$/.test(encoded) || !/^[0-9a-f]{64}$/.test(signature)) return null;

  const userId = Buffer.from(encoded, "base64url").toString("utf8");
  if (!UUID_RE.test(userId)) return null;

  const expected = Buffer.from(hmacHex(secret, userId), "hex");
  const actual = Buffer.from(signature, "hex");
  if (expected.length !== actual.length || !timingSafeEqual(expected, actual)) return null;
  return userId;
}
