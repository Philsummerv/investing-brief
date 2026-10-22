"""Story 3.13: chat writes one llm_usage row per Claude call, priced from a table that matches research's."""

from __future__ import annotations

import ast
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from chat.assistant import run_agent
from chat.db import InMemoryStorage
from chat.tools import ToolContext
from chat.usage import MODEL_PRICES, UsageRecorder, cost_usd, usage_row
from tests.conftest import NOW, USER_ID, FakeClaude, make_assistant, response, text_block, tool_use_block

CHAT_USAGE = Path(__file__).resolve().parents[1] / "chat" / "usage.py"
RESEARCH_CONFIG = Path(__file__).resolve().parents[2] / "research" / "research" / "config.py"


def _price_table(path: Path) -> tuple[dict[str, tuple[str, ...]], str, str]:
    """(MODEL_PRICES as {model: _price args}, WEB_SEARCH_USD_PER_1K literal, the `_price` function's AST)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    table: dict[str, tuple[str, ...]] = {}
    web_search = price_fn = ""
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "_price":
            price_fn = ast.dump(node, annotate_fields=False)
        target = (
            node.target
            if isinstance(node, ast.AnnAssign)
            else (node.targets[0] if isinstance(node, ast.Assign) else None)
        )
        name = getattr(target, "id", None)
        if name == "MODEL_PRICES":
            assert isinstance(node.value, ast.Dict)
            for key, call in zip(node.value.keys, node.value.values, strict=True):
                assert isinstance(key, ast.Constant) and isinstance(call, ast.Call)
                table[key.value] = tuple(ast.literal_eval(a) for a in call.args)
        elif name == "WEB_SEARCH_USD_PER_1K":
            web_search = ast.dump(node.value)
    return table, web_search, price_fn


@pytest.mark.skipif(not RESEARCH_CONFIG.exists(), reason="needs the full repo checkout (services/research)")
def test_chat_price_table_matches_research() -> None:
    chat, research = _price_table(CHAT_USAGE), _price_table(RESEARCH_CONFIG)
    assert chat[0] and chat[0] == research[0], "update services/chat/chat/usage.py MODEL_PRICES to match research"
    assert chat[1] and chat[1] == research[1]
    assert chat[2] and chat[2] == research[2]


def test_cost_math() -> None:
    p = MODEL_PRICES["claude-opus-5"]
    assert (p.input, p.output, p.cache_read, p.cache_write) == (
        Decimal("5.00"), Decimal("25.00"), Decimal("0.50"), Decimal("6.2500"),
    )  # fmt: skip
    # 1M in + 1M out + 1M cache read + 1M cache write + 3 searches at $0.01 each
    assert cost_usd("claude-opus-5", 10**6, 10**6, 10**6, 10**6, 3) == Decimal("36.780000")
    assert cost_usd("claude-sonnet-5-20261001", 10**6) == Decimal("2.000000")  # dated id, longest prefix


def test_usage_row_counts_cache_and_searches_on_the_et_day() -> None:
    usage = SimpleNamespace(
        input_tokens=1_000, output_tokens=200, cache_read_input_tokens=5_000, cache_creation_input_tokens=300,
        server_tool_use=SimpleNamespace(web_search_requests=2),
    )  # fmt: skip
    resp = SimpleNamespace(model="claude-opus-4-8", stop_reason="refusal", usage=usage)
    row = usage_row(resp, user_id=USER_ID, now=datetime(2026, 10, 22, 2, 30, tzinfo=UTC))  # 22:30 ET on the 21st

    assert (row.usage_date, row.stage, row.model, row.user_id, row.outcome) == (
        date(2026, 10, 21), "chat", "claude-opus-4-8", USER_ID, "refused",
    )  # fmt: skip
    assert (row.input_tokens, row.output_tokens, row.cache_read_tokens, row.cache_write_tokens) == (
        1_000,
        200,
        5_000,
        300,
    )
    assert row.web_search_requests == 2
    assert row.cost_usd == cost_usd("claude-opus-4-8", 1_000, 200, 5_000, 300, 2)


def test_every_model_call_in_a_reply_is_one_row(storage, settings) -> None:
    client = FakeClaude([response(tool_use_block("get_holdings"), stop_reason="tool_use"), response(text_block("Hi."))])
    reply = make_assistant(storage, settings, client).respond(storage.get_profile(USER_ID), "web", "What do I own?")

    assert reply.status == "ok"
    rows = storage.llm_usage
    assert len(rows) == 2 == len(client.calls)
    assert {(r.stage, r.user_id, r.model, r.usage_date, r.outcome) for r in rows} == {
        ("chat", USER_ID, "claude-opus-5", NOW.date(), "ok")
    }
    # The conftest response: 100 input, 20 output, 50 cache read.
    assert all((r.input_tokens, r.output_tokens, r.cache_read_tokens) == (100, 20, 50) for r in rows)
    assert all(r.cost_usd == cost_usd("claude-opus-5", 100, 20, 50) for r in rows)


def test_refused_and_guard_retry_calls_are_recorded(storage, settings) -> None:
    client = FakeClaude([
        response(text_block("You should buy AAPL now.")),
        response(stop_reason="refusal"),
    ])  # fmt: skip
    reply = make_assistant(storage, settings, client).respond(storage.get_profile(USER_ID), "web", "Should I buy?")
    assert reply.status == "guard_fallback"
    assert [r.outcome for r in storage.llm_usage] == ["ok", "refused"]


def test_a_failed_ledger_write_never_costs_the_user_their_answer(storage, settings, caplog) -> None:
    class Broken(InMemoryStorage):
        def insert_llm_usage(self, row):
            raise RuntimeError("db down")

    broken = Broken()
    broken.profiles = storage.profiles
    reply = make_assistant(broken, settings, FakeClaude([response(text_block("Hello."))])).respond(
        broken.get_profile(USER_ID), "web", "hi"
    )
    assert reply.status == "ok" and reply.text == "Hello."
    assert "llm_usage write failed" in caplog.text


def test_run_agent_reports_every_response(storage) -> None:
    seen = []
    client = FakeClaude([response(stop_reason="pause_turn"), response(text_block("Done."))])
    ctx = ToolContext(storage=storage, profile=storage.get_profile(USER_ID), today=NOW.date())
    run_agent(client, model="claude-opus-5", system=[], messages=[], tool_ctx=ctx, on_response=seen.append)
    assert len(seen) == 2


def test_recorder_uses_its_clock() -> None:
    mem = InMemoryStorage()
    UsageRecorder(mem, now=lambda: NOW).record(response(text_block("x")), user_id=None)
    assert mem.llm_usage[0].usage_date == date(2026, 9, 16) and mem.llm_usage[0].user_id is None


def test_a_rate_limited_request_writes_no_usage_rows(storage, settings) -> None:
    settings.chat_daily_message_cap = 0
    client = FakeClaude([])
    reply = make_assistant(storage, settings, client).respond(storage.get_profile(USER_ID), "web", "hi")
    assert reply.status == "rate_limited" and client.calls == [] and storage.llm_usage == []
