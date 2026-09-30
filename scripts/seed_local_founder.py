"""Seed an onboarded founder user in a LOCAL Supabase stack (CI integration job, Codespaces founder loop).

Steps (Story 3.7):
  1. `public.create_invite(email)` through DATABASE_URL (the invite gate, CONTRACTS #beta-access).
  2. Create the user with the Supabase Auth admin API (POST /auth/v1/admin/users) with
     `user_metadata.invite_token` and `email_confirm: true`, so the require_invite trigger claims the invite.
  3. Profile: onboarding_done, America/New_York, delivery 07:00, email channel, format_only questionnaire.
  4. Holdings AAPL, MSFT, VTI (they must exist in `securities`; supabase/seed.sql loads them).

Idempotent: an existing user with the same email is reused and their profile and holdings are reset.
Prints `FOUNDER_USER_ID=<uuid>` on the last line (append it to $GITHUB_ENV in CI).

Usage (any venv with httpx + psycopg, e.g. services/research/.venv):
  eval "$(supabase status -o env)"   # DB_URL, API_URL, SERVICE_ROLE_KEY (or SECRET_KEY)
  python scripts/seed_local_founder.py --email founder@example.com

Refuses non-local database and API hosts unless --allow-remote is passed.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sys
from urllib.parse import urlparse

import httpx
import psycopg
from psycopg.types.json import Jsonb

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "db", "supabase_db"}
HOLDINGS = [("AAPL", 10), ("MSFT", 5), ("VTI", 20)]
QUESTIONNAIRE = {
    "version": 1,
    "experience": "beginner",
    "account_types": ["taxable"],
    "interests": [],
    "exclusions": "",
    "brief_length": "standard",
    "tone": "plain",
    "chat_style": "balanced",
    "chat_glossary": True,
    "chat_focus": "general",
}


def env_first(*names: str) -> str | None:
    return next((os.environ[n] for n in names if os.environ.get(n)), None)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--email", default="founder@example.com")
    p.add_argument("--password", default=None, help="default: random (sign in with a magic link or reset)")
    p.add_argument("--display-name", default="Founder")
    p.add_argument("--database-url", default=env_first("DATABASE_URL", "DB_URL"))
    p.add_argument("--api-url", default=env_first("SUPABASE_URL", "API_URL"))
    p.add_argument(
        "--service-role-key", default=env_first("SUPABASE_SERVICE_ROLE_KEY", "SERVICE_ROLE_KEY", "SECRET_KEY")
    )
    p.add_argument("--allow-remote", action="store_true", help="allow a non-local database or API host")
    return p.parse_args(argv)


def check_local(url: str, what: str, allow_remote: bool) -> None:
    host = urlparse(url).hostname or ""
    if host not in LOCAL_HOSTS and not allow_remote:
        raise SystemExit(f"{what} host {host!r} is not local; pass --allow-remote if you really mean it")


def create_auth_user(api_url: str, key: str, email: str, password: str, invite_token: str, name: str) -> str:
    resp = httpx.post(
        f"{api_url.rstrip('/')}/auth/v1/admin/users",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"invite_token": invite_token, "display_name": name},
        },
        timeout=30,
    )
    if resp.status_code >= 400:
        raise SystemExit(f"auth admin create user failed: HTTP {resp.status_code} {resp.text[:500]}")
    return str(resp.json()["id"])


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not (args.database_url and args.api_url and args.service_role_key):
        raise SystemExit(
            "need DATABASE_URL/DB_URL, SUPABASE_URL/API_URL and SUPABASE_SERVICE_ROLE_KEY/SERVICE_ROLE_KEY"
        )
    check_local(args.database_url, "DATABASE_URL", args.allow_remote)
    check_local(args.api_url, "API_URL", args.allow_remote)
    email = args.email.strip().lower()

    with psycopg.connect(args.database_url, autocommit=True) as conn:
        row = conn.execute("select id::text from auth.users where lower(email) = %s", (email,)).fetchone()
        if row:
            user_id = row[0]
            print(f"reusing existing user {email}", file=sys.stderr)
        else:
            (token,) = conn.execute(
                "select public.create_invite(%s::text, 1, 'seed_local_founder')", (email,)
            ).fetchone()
            user_id = create_auth_user(
                args.api_url,
                args.service_role_key,
                email,
                args.password or secrets.token_urlsafe(18),
                token,
                args.display_name,
            )
            accepted = conn.execute(
                "select count(*) from public.invites where accepted_user_id = %s", (user_id,)
            ).fetchone()
            if not accepted or accepted[0] != 1:
                raise SystemExit(
                    "user created but the invite was not claimed; check the require_invite trigger"
                )
            print(f"created user {email} through the Auth admin API (invite claimed)", file=sys.stderr)

        updated = conn.execute(
            "update public.profiles set display_name = %s, timezone = 'America/New_York', delivery_channel = 'email', "
            "delivery_time = '07:00', weekend_recap = false, questionnaire = %s, onboarding_done = true, "
            "email_unsubscribed = false, sms_opted_out = false where user_id = %s returning email_verified",
            (args.display_name, Jsonb(QUESTIONNAIRE), user_id),
        ).fetchone()
        if updated is None:
            raise SystemExit(f"no profile row for {user_id}; the on_auth_user_created trigger did not run")
        if not updated[0]:
            raise SystemExit("profile email_verified is false; the sync_profile_email trigger did not run")

        symbols = [s for s, _ in HOLDINGS]
        found = {
            r[0]
            for r in conn.execute("select symbol from public.securities where symbol = any(%s)", (symbols,))
        }
        missing = sorted(set(symbols) - found)
        if missing:
            raise SystemExit(
                f"securities missing {missing}; run supabase/seed.sql or scripts/seed_securities.py"
            )
        conn.execute("delete from public.holdings where user_id = %s", (user_id,))
        for symbol, shares in HOLDINGS:
            conn.execute(
                "insert into public.holdings (user_id, symbol, shares, account_type) values (%s, %s, %s, 'taxable')",
                (user_id, symbol, shares),
            )
        print(f"profile onboarded with holdings {', '.join(symbols)}", file=sys.stderr)

    print(f"FOUNDER_USER_ID={user_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
