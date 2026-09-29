"""SMS opt-out / opt-in / help handling (CONTRACTS "SMS opt-out"), always before any model call.

FCC rules (April 2025) let people revoke consent by any reasonable means, so besides carrier keywords
we also catch short plain-language requests such as "stop texting me" or "remove me".
"""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from chat.config import Settings
from chat.db import Storage
from chat.policy import DISCLAIMER_VERSION, SMS_FOOTER

log = logging.getLogger(__name__)


class Keyword(Enum):
    STOP = "stop"
    START = "start"
    HELP = "help"


STOP_WORDS = frozenset({"STOP", "STOPALL", "UNSUBSCRIBE", "CANCEL", "END", "QUIT", "REVOKE", "OPT OUT", "OPTOUT"})
START_WORDS = frozenset({"START", "UNSTOP", "YES"})
HELP_WORDS = frozenset({"HELP", "INFO"})

PLAIN_OPT_OUT_MAX_CHARS = 60

_PLAIN_OPT_OUT = re.compile(
    r"""
      \bstop\s+(?:texting|txting|messaging|msging|contacting)\b
    | \bstop\s+sending\s+(?:me\s+)?(?:texts?|txts?|messages?|msgs?|sms|these|this|them)\b
    | \b(?:don'?t|do\s+not|never)\s+(?:text|txt|message|msg|sms|contact)\s+me\b
    | \bremove\s+me\b
    | \btake\s+me\s+off\b
    | \bno\s+more\s+(?:texts?|txts?|messages?|msgs?|sms)\b
    | \bunsubscribe\s+me\b
    | \bopt\s+me\s+out\b
    | \bleave\s+me\s+alone\b
    """,
    re.I | re.X,
)
# "please don't remove me", "never stop texting me": a negation right before the phrase flips its meaning.
_NEGATED = re.compile(r"\b(?:don'?t|do\s+not|never|not)\s+(?:please\s+)?$", re.I)


_KEEP_PUNCTUATION = frozenset("'-.,!?;:")


def _normalize(text: str) -> str:
    """NFKC, curly quotes to ASCII, emoji/symbols and double quotes removed, whitespace collapsed, surrounding
    punctuation stripped (SMS-002)."""
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("‘", "'")
    kept = [ch for ch in text if ch in _KEEP_PUNCTUATION or unicodedata.category(ch)[0] in ("L", "N") or ch.isspace()]
    return " ".join("".join(kept).split()).strip(".!?,;:'- ")


# A short message made only of opt-out words plus filler ("please stop", "STOP ALL", "I said stop",
# "unsubscribe please", "opt-out") is an opt-out. Any other word ("don't", "buying", "loss") disqualifies it.
_OPT_OUT_TOKENS = frozenset({"stop", "stopall", "unsubscribe", "cancel", "end", "quit", "revoke", "optout"})
_FILLER_TOKENS = frozenset({"please", "pls", "plz", "now", "all", "thanks", "thank", "you", "i", "said", "just"})


def _tokens(normalized: str) -> list[str]:
    lowered = re.sub(r"\bopt[\s-]*out\b", "optout", normalized.lower())
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", lowered)


def classify_keyword(text: str) -> Keyword | None:
    """Carrier keywords must be the whole message (case-insensitive; quotes, emoji, punctuation ignored)."""
    normalized = _normalize(text)
    tokens = _tokens(normalized)
    word = " ".join(tokens).upper()
    if word in START_WORDS:
        return Keyword.START
    if word in HELP_WORDS:
        return Keyword.HELP
    if (
        tokens
        and len(normalized) <= PLAIN_OPT_OUT_MAX_CHARS
        and all(t in _OPT_OUT_TOKENS or t in _FILLER_TOKENS for t in tokens)
        and any(t in _OPT_OUT_TOKENS for t in tokens)
    ):
        return Keyword.STOP
    if is_plain_language_opt_out(text):
        return Keyword.STOP
    return None


def is_plain_language_opt_out(text: str) -> bool:
    normalized = _normalize(text)
    if not normalized or len(normalized) > PLAIN_OPT_OUT_MAX_CHARS:
        return False
    for match in _PLAIN_OPT_OUT.finditer(normalized):
        if match.group(0).lower().startswith(("don", "do not", "never")) or not _NEGATED.search(
            normalized[: match.start()]
        ):
            return True
    return False


# Inbound email (CONTRACTS "Inbound email", PRD D12 as overridden by O4): unambiguous phrases only. The SMS
# lists above are deliberately not reused; "cancel", "end", or "remove me" in a reply to a brief are too
# ambiguous.
EMAIL_OPT_OUT_WORDS = frozenset({"STOP", "UNSUBSCRIBE", "STOPALL", "OPT OUT", "OPTOUT"})
_EMAIL_OPT_OUT = re.compile(
    r"""
      \bunsubscribe\s+me\b
    | \bplease\s+unsubscribe\b
    | \bstop\s+emailing\s+me\b
    | \bstop\s+sending\s+(?:me\s+)?(?:these|this|the)\s+emails\b
    | \bno\s+more\s+emails\b
    | \bopt\s+me\s+out\b
    | \b(?:remove\s+me\s+from|take\s+me\s+off)\s+(?:this|the|your)\s+(?:mailing\s+list|list|emails)\b
    """,
    re.I | re.X,
)
_EMAIL_NEGATED = re.compile(r"\b(?:don'?t|do\s+not|never|not)\s+(?:[a-z']+\s+){0,3}$", re.I)


def is_email_opt_out(text: str) -> bool:
    """True only for the unambiguous email opt-outs in CONTRACTS; everything else goes to chat."""
    stripped = text.replace("’", "'").strip()
    if "?" in stripped:
        return False
    normalized = " ".join(stripped.split()).rstrip(".!,;:'\" ")
    if not normalized or len(normalized) > PLAIN_OPT_OUT_MAX_CHARS:
        return False
    if normalized.upper() in EMAIL_OPT_OUT_WORDS:
        return True
    return any(not _EMAIL_NEGATED.search(normalized[: match.start()]) for match in _EMAIL_OPT_OUT.finditer(normalized))


def stop_text() -> str:
    return "Investing Brief: You're unsubscribed and won't receive more texts from us. Reply START to resubscribe."


def start_text() -> str:
    return f"Investing Brief: You're resubscribed to text messages. {SMS_FOOTER}"


def help_text(settings: Settings) -> str:
    return (
        "Investing Brief: daily educational market briefs and chat, not financial advice. "
        f"Help: {settings.support_email} or {settings.app_base_url.rstrip('/')}/settings. "
        "Msg & data rates may apply. Reply STOP to opt out."
    )


@dataclass
class KeywordResult:
    keyword: Keyword
    reply: str


class ConsentNotPersistedError(RuntimeError):
    """An SMS opt-out/opt-in could not be saved, even after a retry. The caller must not confirm it."""


def masked_phone(phone: str) -> str:
    return phone[:-4].rstrip("0123456789") + "***" + phone[-4:] if len(phone) > 4 else "***"


def _persist[T](action: Callable[[], T], *, what: str, from_phone: str) -> T:
    """Run a storage action, retrying once (SMS-003). A second failure raises ConsentNotPersistedError."""
    try:
        return action()
    except Exception:
        log.warning("%s failed for %s; retrying once", what, masked_phone(from_phone), exc_info=True)
    try:
        return action()
    except Exception as exc:
        log.error(
            "ALERT sms_consent_not_persisted: %s failed twice for %s; no confirmation sent, returning 500 so "
            "Twilio retries",
            what,
            masked_phone(from_phone),
            exc_info=True,
        )
        raise ConsentNotPersistedError(what) from exc


def is_compliance_keyword(body: str) -> bool:
    """STOP/START/HELP that must be persisted and confirmed; a bare YES may just be conversation."""
    keyword = classify_keyword(body)
    return keyword is not None and not (keyword is Keyword.START and _normalize(body).upper() == "YES")


def handle_sms_keyword(storage: Storage, settings: Settings, from_phone: str, body: str) -> KeywordResult | None:
    """Handle STOP/START/HELP. Raises ConsentNotPersistedError when a state change can't be saved."""
    keyword = classify_keyword(body)
    if keyword is None:
        return None
    if keyword is Keyword.HELP:
        return KeywordResult(keyword, help_text(settings))

    # Opt-outs apply to the number whether or not it was verified.
    profile = _persist(
        lambda: storage.get_profile_by_phone(from_phone, verified_only=False),
        what="profile lookup",
        from_phone=from_phone,
    )
    raw = " ".join(body.split())[:PLAIN_OPT_OUT_MAX_CHARS]
    if keyword is Keyword.STOP:
        # SMS-001 (CONTRACTS C14): a number with no profile still gets an sms_opt_out row, with no user_id,
        # so the opt-out follows the number (public.sms_number_opted_out).
        user_id = profile.user_id if profile is not None else None
        if user_id is None:
            log.info("SMS opt-out from a number with no profile; recording a number-level opt-out")

        def opt_out() -> None:
            if user_id is not None:
                storage.set_sms_opted_out(user_id, True)
            storage.insert_consent(
                user_id,
                "sms_opt_out",
                f'Texted "{raw}" from {from_phone} to {settings.twilio_from_number}: opted out of Investing Brief SMS.',
                DISCLAIMER_VERSION,
                channel_address=from_phone,
            )

        _persist(opt_out, what="SMS opt-out", from_phone=from_phone)
        return KeywordResult(keyword, stop_text())

    # A bare "yes" is ordinary conversation unless the number is currently opted out.
    if _normalize(body).upper() == "YES" and (profile is None or not profile.sms_opted_out):
        return None
    # A START from a number with no profile is recorded too (C14), so it clears a number-level opt-out.
    start_user_id = profile.user_id if profile is not None else None

    def opt_in() -> None:
        if start_user_id is not None:
            storage.set_sms_opted_out(start_user_id, False)
        storage.insert_consent(
            start_user_id,
            "sms_opt_in",
            f'Texted "{raw}" from {from_phone} to {settings.twilio_from_number}: opted back in to Investing Brief SMS.',
            DISCLAIMER_VERSION,
            channel_address=from_phone,
        )

    _persist(opt_in, what="SMS opt-in", from_phone=from_phone)
    return KeywordResult(keyword, start_text())
