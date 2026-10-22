"""The chat assistant: rate limit, tool-using Claude loop, output guard, and code-inserted disclaimers."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from chat.config import Settings
from chat.db import Channel, Profile, Storage, StoredMessage, local_today
from chat.embeddings import Embedder
from chat.policy import (
    DISCLAIMER_SHORT,
    DISCLAIMER_SMS,
    GUARD_REMINDER,
    SAFE_REFRAME,
    SAFE_REFRAME_SMS,
    SMS_BODY_MAX_CHARS,
    SMS_FOOTER,
    build_system_prompt,
    find_directive_language,
    gsm7_length,
    to_gsm7,
)
from chat.rate_limit import check_daily_limit, limit_reached_text
from chat.tools import TOOL_DEFINITIONS, ToolContext, execute_tool
from chat.usage import UsageRecorder

log = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept a mid-conversation `role: "system"` message in `messages` (no beta header). Kept
# conservative: only the Opus 5 family. Any other model gets the guard reminder in the top-level `system`.
MID_CONVERSATION_SYSTEM_MODELS = frozenset({"claude-opus-5", "claude-opus-5-5"})
# Models documented to accept `fallbacks="default"`. Others get no fallback; refusals are still handled.
FALLBACK_MODELS = frozenset({"claude-opus-5", "claude-opus-5-5", "claude-fable-5", "claude-fable-5-1"})
MAX_INPUT_CHARS = 4000

ERROR_TEXT = "Sorry, I'm having trouble answering right now. Please try again in a few minutes."
EMPTY_TEXT = "Sorry, I couldn't put together an answer to that. Could you rephrase or ask it another way?"

ReplyStatus = Literal["ok", "rate_limited", "guard_regenerated", "guard_fallback", "refused", "empty", "error"]


@dataclass
class Reply:
    text: str
    channel: Channel
    status: ReplyStatus
    disclaimer: str = DISCLAIMER_SHORT
    conversation_id: str | None = None

    def __post_init__(self) -> None:
        if self.channel == "sms":
            self.disclaimer = DISCLAIMER_SMS


@dataclass
class AgentResult:
    text: str
    model: str | None
    stop_reason: str | None
    input_tokens: int = 0
    output_tokens: int = 0
    transcript: list[dict[str, Any]] = field(default_factory=list)

    @property
    def refused(self) -> bool:
        return self.stop_reason == "refusal"


def _block_to_dict(block: Any) -> dict[str, Any]:
    if isinstance(block, dict):
        return block
    if hasattr(block, "model_dump"):
        return block.model_dump(mode="json", exclude_none=True)
    return dict(vars(block))


def _block_type(block: Any) -> str | None:
    return block.get("type") if isinstance(block, dict) else getattr(block, "type", None)


def blocks_for_echo(content: list[Any]) -> list[Any]:
    """Prepare response content to send back as the assistant turn.

    After a server-side fallback, thinking and tool_use blocks that precede the final `fallback` marker
    belong to the declined attempt and must not be echoed; the marker itself is dropped as well.
    """
    boundary = max((i for i, b in enumerate(content) if _block_type(b) == "fallback"), default=-1)
    if boundary < 0:
        return list(content)
    kept = [
        b
        for b in content[:boundary]
        if _block_type(b) not in {"thinking", "redacted_thinking", "tool_use", "server_tool_use"}
    ]
    return kept + list(content[boundary + 1 :])


def _usage_tokens(usage: Any) -> tuple[int, int]:
    if usage is None:
        return 0, 0
    prompt = sum(
        getattr(usage, name, 0) or 0
        for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )
    return prompt, getattr(usage, "output_tokens", 0) or 0


def run_agent(
    client: Any,
    *,
    model: str,
    system: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    tool_ctx: ToolContext,
    max_iterations: int = 6,
    max_tokens: int = 8000,
    effort: str = "medium",
    on_response: Callable[[Any], None] | None = None,
) -> AgentResult:
    """Manual tool loop: full response.content goes back each turn, all tool_results in one user message.

    `on_response` sees every Messages API response (each one is billed), for the llm_usage ledger."""
    msgs = list(messages)
    result = AgentResult(text="", model=None, stop_reason=None)
    for iteration in range(max_iterations):
        last_iteration = iteration == max_iterations - 1
        response = client.beta.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=msgs,
            tools=TOOL_DEFINITIONS,
            tool_choice={"type": "none"} if last_iteration else {"type": "auto"},
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
            cache_control={"type": "ephemeral"},
            **fallback_kwargs(model),
        )
        if on_response is not None:
            on_response(response)
        prompt_tokens, output_tokens = _usage_tokens(response.usage)
        result.input_tokens += prompt_tokens
        result.output_tokens += output_tokens
        result.model = response.model
        result.stop_reason = response.stop_reason

        if response.stop_reason == "refusal":
            return result

        content = blocks_for_echo(list(response.content))
        result.transcript.append({"role": "assistant", "content": [_block_to_dict(b) for b in content]})

        if response.stop_reason == "pause_turn":
            msgs.append({"role": "assistant", "content": content})
            continue

        tool_uses = [b for b in content if _block_type(b) == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_uses:
            result.text = "\n\n".join(
                b.text for b in content if _block_type(b) == "text" and getattr(b, "text", "")
            ).strip()
            return result

        msgs.append({"role": "assistant", "content": content})
        tool_results = []
        for block in tool_uses:
            output, is_error = execute_tool(tool_ctx, block.name, dict(block.input or {}))
            tool_results.append(
                {"type": "tool_result", "tool_use_id": block.id, "content": output, "is_error": is_error}
            )
        msgs.append({"role": "user", "content": tool_results})
        result.transcript.append({"role": "user", "content": tool_results})

    log.warning("agent loop hit max_iterations=%s without a final answer", max_iterations)
    return result


def fallback_kwargs(model: str) -> dict[str, Any]:
    """`fallbacks="default"` + its beta header for models documented to accept it; nothing otherwise."""
    if model in FALLBACK_MODELS:
        return {"fallbacks": "default", "betas": [FALLBACK_BETA]}
    return {}


def supports_mid_conversation_system(model: str) -> bool:
    return model in MID_CONVERSATION_SYSTEM_MODELS


def with_guard_reminder(
    model: str, system: list[dict[str, Any]], messages: list[dict[str, Any]], reminder: str
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(system, messages) for the guard retry: a trailing system message where the model accepts one,
    otherwise an extra top-level system block after the cached prompt."""
    if supports_mid_conversation_system(model):
        return system, [*messages, {"role": "system", "content": reminder}]
    return [*system, {"type": "text", "text": reminder}], messages


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

_MD_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def to_sms_body(text: str, max_septets: int = SMS_BODY_MAX_CHARS) -> str:
    """GSM-7 plain text without Markdown, capped at max_septets (cut at a word boundary)."""
    text = _MD_LINK.sub(r"\1 (\2)", to_gsm7(text))
    text = re.sub(r"(\*\*|__|`)", "", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"^\s*[-*]\s+", "", text, flags=re.M)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if gsm7_length(text) <= max_septets:
        return text
    cut = text
    while gsm7_length(cut) > max_septets - 3:
        cut = cut[: len(cut) - max(1, gsm7_length(cut) - (max_septets - 3))]
    space = cut.rfind(" ")
    if space > max_septets // 2:
        cut = cut[:space]
    return cut.rstrip(" ,;:-") + "..."


def disclaimer_for(channel: Channel) -> str:
    return DISCLAIMER_SMS if channel == "sms" else DISCLAIMER_SHORT


def format_reply(body: str, channel: Channel, *, first_of_day: bool) -> str:
    """Code-inserted disclaimers (CONTRACTS disclaimer table).

    - sms: every reply is DISCLAIMER_SMS + body + SMS_FOOTER, GSM-7, at most SMS_MAX_SEPTETS (3 segments)
    - web: never prefixed; the UI shows the disclaimer permanently
    """
    if channel == "sms":
        return to_gsm7(f"{DISCLAIMER_SMS}\n\n{to_sms_body(body)}\n\n{SMS_FOOTER}")
    return body


def sms_notice(text: str) -> str:
    """A service notice by SMS (not chat content): GSM-7 text plus the STOP/HELP footer."""
    return to_gsm7(f"{text}\n\n{SMS_FOOTER}")


def _strip_code_inserted(content: str) -> str:
    for disclaimer in (DISCLAIMER_SHORT, DISCLAIMER_SMS):
        if content.startswith(disclaimer):
            content = content[len(disclaimer) :]
    if content.rstrip().endswith(SMS_FOOTER):
        content = content.rstrip()[: -len(SMS_FOOTER)]
    return content.strip()


def history_to_messages(history: list[StoredMessage]) -> list[dict[str, Any]]:
    msgs: list[dict[str, Any]] = []
    for m in history:
        content = _strip_code_inserted(m.content) if m.role == "assistant" else m.content
        if not content:
            continue
        if msgs and msgs[-1]["role"] == m.role:
            msgs[-1]["content"] += "\n\n" + content
        else:
            msgs.append({"role": m.role, "content": content})
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


# ---------------------------------------------------------------------------
# Assistant
# ---------------------------------------------------------------------------


class Assistant:
    def __init__(
        self,
        storage: Storage,
        client: Any,
        settings: Settings,
        *,
        embedder: Embedder | None = None,
        now: Callable[[], datetime] | None = None,
        recorder: UsageRecorder | None = None,
    ) -> None:
        self.storage = storage
        self.client = client
        self.settings = settings
        self.embedder = embedder
        self._now = now or (lambda: datetime.now(UTC))
        # docs/CONTRACTS.md#llm-usage: every chat model call is a `stage='chat'` row. It counts toward the shared
        # daily total (LLM_DAILY_BUDGET_USD) but is never blocked by it; chat is capped per user per day instead.
        self.recorder = recorder or UsageRecorder(storage, now=self._now)

    def _run(self, system: list[dict[str, Any]], messages: list[dict[str, Any]], ctx: ToolContext) -> AgentResult:
        user_id = ctx.profile.user_id
        return run_agent(
            self.client,
            model=self.settings.model_chat,
            system=system,
            messages=messages,
            tool_ctx=ctx,
            max_iterations=self.settings.chat_max_iterations,
            max_tokens=self.settings.chat_max_tokens,
            effort=self.settings.chat_effort,
            on_response=lambda response: self.recorder.record(response, user_id=user_id),
        )

    def respond(self, user: Profile, channel: Channel, text: str) -> Reply:
        text = text.strip()[:MAX_INPUT_CHARS]
        today = local_today(user, self._now())
        conversation_id = self.storage.get_or_create_conversation(user.user_id, channel, today)

        limit = check_daily_limit(
            self.storage,
            user.user_id,
            today,
            self.settings.chat_daily_message_cap,
            channel=channel,
            sms_cap=self.settings.chat_sms_daily_message_cap,
        )
        if not limit.allowed:
            self.storage.append_message(conversation_id, user.user_id, "user", text)
            reply_text = format_reply(limit_reached_text(limit), channel, first_of_day=False)
            self.storage.append_message(conversation_id, user.user_id, "assistant", reply_text)
            return Reply(reply_text, channel, "rate_limited", conversation_id=conversation_id)

        first_of_day = self.storage.count_messages(conversation_id, "assistant") == 0
        history = self.storage.recent_messages(conversation_id, self.settings.chat_history_messages)
        self.storage.append_message(conversation_id, user.user_id, "user", text)

        messages = history_to_messages(history)
        if messages and messages[-1]["role"] == "user":
            messages[-1]["content"] += "\n\n" + text
        else:
            messages.append({"role": "user", "content": text})

        system = build_system_prompt(user, channel, today, self.settings.personalization_mode)
        ctx = ToolContext(
            storage=self.storage,
            profile=user,
            today=today,
            embedder=self.embedder,
            corpus_version=self.settings.kb_corpus_version or None,
            personalization_mode=self.settings.personalization_mode,
            commentary_visible=self.settings.commentary_section_enabled,
        )

        status: ReplyStatus = "ok"
        reframe = SAFE_REFRAME_SMS if channel == "sms" else SAFE_REFRAME
        transcript: list[dict[str, Any]] = []
        input_tokens = output_tokens = 0
        model: str | None = None
        try:
            result = self._run(system, messages, ctx)
            input_tokens, output_tokens = result.input_tokens, result.output_tokens
            model, transcript = result.model, result.transcript
            body = result.text

            if result.refused:
                status, body = "refused", reframe
            elif hits := find_directive_language(body):
                log.warning("output guard hit (%s); regenerating", ",".join(sorted({h.rule for h in hits})))
                reminder = GUARD_REMINDER.format(rules=", ".join(sorted({h.rule for h in hits})))
                retry_system, retry_messages = with_guard_reminder(self.settings.model_chat, system, messages, reminder)
                retry = self._run(retry_system, retry_messages, ctx)
                input_tokens += retry.input_tokens
                output_tokens += retry.output_tokens
                transcript += [{"role": "system", "content": reminder}, *retry.transcript]
                model = retry.model or model
                if not retry.refused and retry.text and not find_directive_language(retry.text):
                    status, body = "guard_regenerated", retry.text
                else:
                    status, body = "guard_fallback", reframe
            elif not body:
                status, body = "empty", EMPTY_TEXT
        except Exception:
            log.exception("assistant failed for channel=%s", channel)
            status, body = "error", ERROR_TEXT

        reply_text = format_reply(body, channel, first_of_day=first_of_day)
        self.storage.append_message(
            conversation_id,
            user.user_id,
            "assistant",
            reply_text,
            content_blocks={"status": status, "turns": transcript} if transcript else {"status": status},
            model=model,
            input_tokens=input_tokens or None,
            output_tokens=output_tokens or None,
        )
        return Reply(reply_text, channel, status, conversation_id=conversation_id)
