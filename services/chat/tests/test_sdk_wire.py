"""Runs the real anthropic SDK against a mock HTTP transport to check the request and response wire shapes."""

import json

import anthropic
import httpx2

from chat.assistant import FALLBACK_BETA, Assistant
from tests.conftest import NOW, USER_ID

USAGE = {"input_tokens": 10, "output_tokens": 5, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}


def message(content, stop_reason, model="claude-opus-5"):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": USAGE,
    }


def test_real_sdk_request_and_response_shapes(storage, settings):
    requests: list[tuple[dict, dict]] = []
    scripted = [
        message(
            [
                {"type": "thinking", "thinking": "", "signature": "sig-1"},
                {"type": "tool_use", "id": "toolu_01", "name": "get_holdings", "input": {}},
            ],
            "tool_use",
        ),
        message([{"type": "text", "text": "You should sell AAPL now."}], "end_turn"),
        message([{"type": "text", "text": "Here are considerations about AAPL from your brief."}], "end_turn"),
    ]

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append((dict(request.headers), json.loads(request.content)))
        return httpx2.Response(200, json=scripted[len(requests) - 1])

    client = anthropic.Anthropic(
        api_key="test-key",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)),
    )
    assistant = Assistant(storage, client, settings, now=lambda: NOW)
    reply = assistant.respond(storage.get_profile(USER_ID), "web", "Should I sell AAPL?")

    assert reply.status == "guard_regenerated"
    assert len(requests) == 3

    headers, first = requests[0]
    assert FALLBACK_BETA in headers["anthropic-beta"]
    assert first["fallbacks"] == "default"
    assert first["thinking"] == {"type": "adaptive"}
    assert first["output_config"] == {"effort": "medium"}
    assert first["cache_control"] == {"type": "ephemeral"}
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert all(t["strict"] is True for t in first["tools"])

    _, second = requests[1]
    echoed = second["messages"][-2]
    assert echoed["role"] == "assistant"
    assert [b["type"] for b in echoed["content"]] == ["thinking", "tool_use"]
    assert echoed["content"][0]["signature"] == "sig-1"
    tool_results = second["messages"][-1]
    assert tool_results["role"] == "user"
    assert tool_results["content"][0]["type"] == "tool_result"
    assert tool_results["content"][0]["tool_use_id"] == "toolu_01"

    _, retry = requests[2]
    assert retry["messages"][-1]["role"] == "system"
    assert retry["messages"][-2] == {"role": "user", "content": "Should I sell AAPL?"}
