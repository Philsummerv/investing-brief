"""Assert what one pipeline run left in Postgres for a user and date (Story 3.7 AC1).

Checks: the brief passed review and was rendered (it was `ready`), then `delivered`; every delivery row is
`sent`; and each expected stage has a `pipeline_runs` row that succeeded. Exits non-zero with a report
otherwise.

Usage (any venv with psycopg, e.g. services/research/.venv):
  python scripts/check_founder_run.py --user "$FOUNDER_USER_ID" --date 2026-09-16
  python scripts/check_founder_run.py --user ... --date ... --expect-status ready --stages collect,analyze
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import psycopg
from psycopg.rows import dict_row

ALL_STAGES = "collect,analyze,macro,compose,review,deliver"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--user", required=True)
    p.add_argument("--date", required=True)
    p.add_argument("--stages", default=ALL_STAGES)
    p.add_argument("--expect-status", default="delivered", choices=["ready", "delivered"])
    p.add_argument("--database-url", default=os.environ.get("DATABASE_URL") or os.environ.get("DB_URL"))
    args = p.parse_args(argv)
    if not args.database_url:
        raise SystemExit("DATABASE_URL is not set")

    problems: list[str] = []
    with psycopg.connect(args.database_url, row_factory=dict_row) as conn:
        brief = conn.execute(
            "select id, status, review_status, html, markdown, sms_text, items from public.briefs "
            "where user_id = %s and date = %s",
            (args.user, args.date),
        ).fetchone()
        runs = conn.execute(
            "select stage, status, counts, error from public.pipeline_runs where run_date = %s order by started_at",
            (args.date,),
        ).fetchall()
        deliveries = (
            conn.execute(
                "select channel, status, provider_id, error from public.deliveries where brief_id = %s "
                "order by created_at",
                (brief["id"],),
            ).fetchall()
            if brief
            else []
        )

    if brief is None:
        problems.append("no briefs row")
    else:
        if brief["status"] != args.expect_status:
            problems.append(f"brief status {brief['status']!r}, expected {args.expect_status!r}")
        if brief["review_status"] not in ("passed", "rewritten"):
            problems.append(f"brief review_status {brief['review_status']!r}")
        if not (brief["html"] and brief["markdown"] and brief["sms_text"]):
            problems.append(
                "brief was never rendered (html/markdown/sms_text missing): it was not made ready"
            )
        if not (brief["items"] or {}).get("items"):
            problems.append("brief has no items")
    if args.expect_status == "delivered":
        if not deliveries:
            problems.append("no deliveries rows")
        problems += [
            f"delivery {d['channel']} is {d['status']!r}: {d['error']}"
            for d in deliveries
            if d["status"] != "sent"
        ]
    latest = {r["stage"]: r for r in runs}  # ordered by started_at, so the last row per stage wins
    for stage in args.stages.split(","):
        run = latest.get(stage)
        if run is None:
            problems.append(f"no pipeline_runs row for {stage}")
        elif run["status"] != "succeeded":
            problems.append(
                f"pipeline_runs {stage} is {run['status']!r} ({run['error']}) counts={run['counts']}"
            )

    report = {
        "brief": None if brief is None else {k: brief[k] for k in ("status", "review_status")},
        "deliveries": [{k: d[k] for k in ("channel", "status", "provider_id")} for d in deliveries],
        "pipeline_runs": [{k: r[k] for k in ("stage", "status", "counts")} for r in runs],
    }
    print(json.dumps(report, indent=2, default=str))
    if problems:
        print("FAILED:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    print("OK", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
