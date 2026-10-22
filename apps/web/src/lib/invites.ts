import { createHash } from "node:crypto";
import type { InviteRow } from "@/lib/database.types";

// Invite checks for signup (docs/CONTRACTS.md#beta-access). Pure functions; the signup server action
// does the lookups with the service role. The database trigger on auth.users is the real gate; these
// checks exist to show a friendly message first.

export type InviteProblem = "missing" | "not_found" | "expired" | "revoked" | "used" | "email_mismatch" | "beta_full";

export const INVITE_TOKEN_RE = /^[0-9a-f]{64}$/;

/** hex(sha256(utf8(token))), matching invites.token_hash. */
export function hashInviteToken(token: string): string {
  return createHash("sha256").update(token, "utf8").digest("hex");
}

/** Normalizes a token from the URL/form; returns null unless it looks like an invite token. */
export function normalizeInviteToken(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const token = raw.trim().toLowerCase();
  return INVITE_TOKEN_RE.test(token) ? token : null;
}

/**
 * What someone typed into the "Invite code" box: the bare code, or the whole invite link pasted in.
 * Email apps sometimes link only `…/signup?invite=` and leave the code as plain text beside it.
 */
export function inviteTokenFromInput(raw: unknown): string | null {
  if (typeof raw !== "string") return null;
  const fromLink = /[?&]invite=([0-9a-f]{64})(?![0-9a-f])/i.exec(raw);
  return normalizeInviteToken(fromLink ? fromLink[1] : raw);
}

type InviteFields = Pick<InviteRow, "email" | "expires_at" | "accepted_at" | "revoked_at">;

/** Same conditions as the `require_invite` trigger, reported one reason at a time. */
export function inviteProblem(invite: InviteFields | null, email: string, now: Date = new Date()): InviteProblem | null {
  if (!invite) return "not_found";
  if (invite.revoked_at) return "revoked";
  if (invite.accepted_at) return "used";
  if (new Date(invite.expires_at).getTime() <= now.getTime()) return "expired";
  if (invite.email && invite.email !== email.trim().toLowerCase()) return "email_mismatch";
  return null;
}

/** BETA_MAX_USERS, default 25. Invalid values fall back to the default. */
export function parseBetaMaxUsers(value: string | undefined): number {
  const n = Number.parseInt(value ?? "", 10);
  return Number.isInteger(n) && n > 0 ? n : 25;
}

export const INVITE_MESSAGES: Record<InviteProblem, string> = {
  missing: "investingbrief.ai is invite-only right now. Ask for an invite link.",
  not_found: "We couldn't find that invitation. Make sure you opened the full link from your invite.",
  expired: "This invite link has expired — ask for a new one.",
  revoked: "This invitation is no longer active.",
  used: "This invite link has already been used. If it was you, log in instead.",
  email_mismatch: "This invitation was sent to a different email address. Sign up with the address it was sent to.",
  beta_full:
    "The beta is full right now, so we can't create new accounts. Your invitation stays valid, so please try again later.",
};
