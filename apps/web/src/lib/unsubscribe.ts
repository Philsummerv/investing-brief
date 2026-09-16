import "server-only";
import { signToken, verifyToken } from "@/lib/unsubscribe-token";

function secret(): string {
  const value = process.env.UNSUBSCRIBE_SIGNING_SECRET;
  if (!value) throw new Error("Missing UNSUBSCRIBE_SIGNING_SECRET. See apps/web/.env.local.example.");
  return value;
}

function baseUrl(): string {
  return (process.env.APP_BASE_URL ?? "http://localhost:3000").replace(/\/$/, "");
}

/** Signs an unsubscribe token (docs/CONTRACTS.md, "Unsubscribe token"). */
export function signUnsubscribeToken(userId: string): string {
  return signToken(userId, secret());
}

/** Returns the user id for a valid token, or null. */
export function verifyUnsubscribeToken(token: string | null | undefined): string | null {
  return verifyToken(token, secret());
}

/** Email footer link: a confirmation page that changes nothing on GET. */
export function unsubscribeUrl(userId: string): string {
  return `${baseUrl()}/unsubscribe?token=${encodeURIComponent(signUnsubscribeToken(userId))}`;
}

/** `List-Unsubscribe` header target; mail clients POST `List-Unsubscribe=One-Click` to it. */
export function oneClickUnsubscribeUrl(userId: string): string {
  return `${baseUrl()}/api/unsubscribe?token=${encodeURIComponent(signUnsubscribeToken(userId))}`;
}
