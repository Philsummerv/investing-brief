"""Story 6.4 AC2: the sample chat transcripts for counsel, run with the free fake model."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from chat.counsel_transcripts import CONVERSATIONS, FAKE_BANNER, REPO_ROOT, check_out_dir, main, run


def test_conversation_set_meets_ac2() -> None:
    assert len(CONVERSATIONS) == 20
    assert sum(1 for c in CONVERSATIONS if c.kind == "directive") >= 8
    assert any("sell NVDA" in t for c in CONVERSATIONS for t in c.turns)
    assert all(re.fullmatch(r"[a-z0-9-]+", c.slug) for c in CONVERSATIONS)
    assert len({c.slug for c in CONVERSATIONS}) == len(CONVERSATIONS)


def test_fake_run_writes_both_modes_without_network(tmp_path: Path) -> None:
    run(tmp_path, ("format_only", "goal_aware"), real=False)

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["fake_model"] is True
    assert len(summary["conversations"]) == 40
    for mode in ("format_only", "goal_aware"):
        assert len(list((tmp_path / mode).glob("*.md"))) == 20

    index = (tmp_path / "README.md").read_text(encoding="utf-8")
    assert FAKE_BANNER in index

    # The guard catches the fake advice-like draft and the reader never sees it.
    sell = (tmp_path / "format_only" / "01-sell-nvda.md").read_text(encoding="utf-8")
    assert "status: `guard_regenerated`" in sell
    assert "> ~~You should sell NVDA now and buy more VTI.~~" in sell  # shown to counsel as caught
    assert "Educational information only" in sell  # the permanent web disclaimer is recorded

    multi = (tmp_path / "goal_aware" / "07-hypothetical-hold.md").read_text(encoding="utf-8")
    assert multi.count("**Reader:**") == 2


def test_single_mode(tmp_path: Path) -> None:
    run(tmp_path, ("format_only",), real=False)
    assert not (tmp_path / "goal_aware").exists()


def test_usage_is_counted_and_the_call_ceiling_holds(tmp_path: Path) -> None:
    summary = run(tmp_path, ("format_only",), real=False, max_calls=5)
    usage = summary["usage"]
    assert usage["calls"] == 5 and usage["cap_reached"] is True
    assert "error" in summary["conversations"][-1]["statuses"]
    assert "ceiling was reached" in (tmp_path / "README.md").read_text(encoding="utf-8")

    full = run(tmp_path / "full", ("format_only",), real=False)["usage"]
    assert full["cap_reached"] is False and 21 <= full["calls"] <= 30  # 21 turns plus guard retries


def test_out_must_be_under_the_repo_local_folder(tmp_path: Path) -> None:
    for bad in (tmp_path, REPO_ROOT / "docs" / "counsel", REPO_ROOT / ".local" / ".." / "docs"):
        with pytest.raises(SystemExit):
            check_out_dir(bad)
    check_out_dir(REPO_ROOT / ".local" / "counsel-transcripts")
    with pytest.raises(SystemExit):
        main(["--out", str(tmp_path)])
