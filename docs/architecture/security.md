# Security

> Extracted verbatim from `docs/architecture.md` (v0.1.5, 2026-09-29) by the Architect for dev agents. **Do not edit here.** Edit `docs/architecture.md`, then re-extract. Cross-service shapes live in `docs/CONTRACTS.md`, which wins on conflict.

- **RLS everywhere** (§9). Brief content is readable only when viewable (CONTRACTS §brief-visibility), so the
  O1 review gate can't be bypassed through the API. Client-writable columns are narrowed by the profile guard trigger. New tables
  default to service-role only.
- **Service role only on servers:** Vercel server code (`server-only` import) and the Python workers.
  The browser gets the anon key and the user JWT only. The `/api/chat` proxy derives `user_id` from the
  verified session, never from the request body.
- **Signup gate in the database:** the `auth.users` insert trigger requires a valid single-use invite
  token (stored only as a sha256 hash and removed from user metadata), so the public anon key can't be used
  to bypass the server action. `create_invite` is service-role only.
- **Admin:** `ADMIN_EMAILS` is checked server-side on every admin render and action. Non-admins get 404.
  Admin writes record `released_by` or `created_by`.
- **Webhooks:**
  - Twilio: HMAC-SHA1 over the public URL and parameters.
  - Inbound email: shared secret (header or Basic auth), constant-time.
  - Resend events: Svix signature with timestamp tolerance.
  - Chat `/chat`: `X-Service-Secret`, constant-time.
  - All reject before parsing work.
- **Signed tokens:** unsubscribe and `/r/` links use HMAC-SHA256 with separate secrets and constant-time
  verification. `/r/` only redirects to URLs inside a valid signature, so it can't be an open redirect.
- **Secrets:** Secret Manager and Vercel env. `.env*` is git-ignored. Rotation is in the runbook. The
  eval key is separate and budget-capped. Production holds no Anthropic API key: Cloud Run signs in to
  Claude with Workload Identity Federation (architecture §11.5, Claude authentication).
- **PII minimization:**
  - No brokerage credentials, account numbers, or SSNs.
  - CSV files are parsed in memory and not stored.
  - Logs contain user ids only.
  - `link_clicks` stores no IP or user agent.
  - Consents store IP and UA, because that is their purpose.
  - Deletion cascades per CONTRACTS §deletion. Consents are detached with a hash.
- **Prompt injection:** in chat, tool results and user free text are wrapped and labeled as data; there
  is no open web. The analyst's web search is limited to allow-listed domains, and source URLs are
  checked against the collected or allowed set before they reach a brief.
- **Transport:** HTTPS only (Vercel, Cloud Run). HSTS comes from the platform defaults.
- **Dependencies:** Dependabot on npm and pip (to add). Pin Python dependencies with a lockfile.
