"""FastAPI entry point: Twilio SMS webhook, inbound email webhook, web chat proxy target, health check."""

from __future__ import annotations

import asyncio
import base64
import hmac
import logging
import threading
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from email.utils import parseaddr
from typing import Annotated, Any

from fastapi import BackgroundTasks, Body, Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from chat.assistant import Assistant, sms_notice
from chat.config import Settings, get_settings
from chat.db import PostgresStorage, Profile, Storage
from chat.email_inbound import (
    EmailSender,
    InboundEmail,
    ResendSender,
    looks_automated,
    parse_inbound,
    reply_subject,
    threading_headers,
    unsubscribe_url,
)
from chat.keywords import ConsentNotPersistedError, handle_sms_keyword, is_compliance_keyword, is_email_opt_out
from chat.policy import DISCLAIMER_LONG, DISCLAIMER_SHORT, DISCLAIMER_VERSION
from chat.twilio import SmsSender, TwilioRestSender, public_request_url, twiml_message, validate_signature

log = logging.getLogger("chat")


@dataclass
class Services:
    settings: Settings
    storage: Storage
    assistant: Assistant
    sms_sender: SmsSender | None = None
    email_sender: EmailSender | None = None


def build_services(settings: Settings) -> Services:
    import anthropic

    from chat.embeddings import VoyageEmbedder

    storage = PostgresStorage(settings.database_url)
    client = anthropic.Anthropic(api_key=settings.anthropic_api_key or None, timeout=60.0, max_retries=2)
    embedder = VoyageEmbedder(settings.voyage_api_key, settings.voyage_model) if settings.voyage_api_key else None
    sms_sender = (
        TwilioRestSender(settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_from_number)
        if settings.twilio_account_sid and settings.twilio_auth_token
        else None
    )
    email_sender = (
        ResendSender(settings.resend_api_key, settings.email_from, settings.email_reply_to)
        if settings.resend_api_key
        else None
    )
    return Services(
        settings=settings,
        storage=storage,
        assistant=Assistant(storage, client, settings, embedder=embedder),
        sms_sender=sms_sender,
        email_sender=email_sender,
    )


def _secret_matches(expected: str, provided: str | None) -> bool:
    return bool(expected) and provided is not None and hmac.compare_digest(expected.encode(), provided.encode())


def _basic_auth_password(authorization: str | None) -> str | None:
    """Password from an HTTP Basic header, for providers that can only embed credentials in the URL."""
    if not authorization or not authorization.lower().startswith("basic "):
        return None
    try:
        decoded = base64.b64decode(authorization[6:].strip(), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    return decoded.partition(":")[2]


# ---------------------------------------------------------------------------
# Channel handlers (run in worker threads)
# ---------------------------------------------------------------------------


def handle_sms(svc: Services, from_phone: str, body: str) -> str | None:
    """Returns the SMS reply text, or None when nothing should be sent."""
    keyword = handle_sms_keyword(svc.storage, svc.settings, from_phone, body)
    if keyword is not None:
        return keyword.reply

    if not svc.settings.sms_enabled:
        # Email-first beta: compliance keywords above still work, but texts never reach the model.
        known = svc.storage.get_profile_by_phone(from_phone, verified_only=False)
        if known is not None and known.sms_opted_out:
            return None
        return sms_notice(
            "Investing Brief: SMS chat isn't available yet - reply by email or on the web at "
            f"{svc.settings.app_base_url.rstrip('/')}/chat."
        )

    profile = svc.storage.get_profile_by_phone(from_phone, verified_only=True)
    if profile is None:
        return sms_notice(
            "Investing Brief doesn't recognize this number. To chat by text, sign up or verify your phone at "
            f"{svc.settings.app_base_url.rstrip('/')}/settings."
        )
    if profile.sms_opted_out:
        return None
    if not body.strip():
        return sms_notice("Sorry, I can only read text messages.")
    return svc.assistant.respond(profile, "sms", body).text


EMAIL_UNSUBSCRIBED_TEXT = (
    "You're unsubscribed from the Investing Brief daily email. Changed your mind? Turn emails back on: "
    "{app_base_url}/settings#email"
)


def _email_footer(settings: Settings, user_id: str | None = None) -> str:
    """Email reply footer. Chat replies pass user_id so the footer carries the signed unsubscribe link."""
    lines = ["", "--", DISCLAIMER_LONG]
    if user_id and settings.unsubscribe_signing_secret:
        link = unsubscribe_url(settings.app_base_url, user_id, settings.unsubscribe_signing_secret)
        lines.append(f"Unsubscribe from Investing Brief emails: {link}")
    elif user_id:
        log.error("UNSUBSCRIBE_SIGNING_SECRET is not set; email reply sent without the signed unsubscribe link")
    lines.append(f"Manage email settings: {settings.app_base_url.rstrip('/')}/settings#email")
    if settings.email_physical_address:
        lines.append(settings.email_physical_address)
    return "\n".join(lines)


def handle_email(svc: Services, profile: Profile, msg: InboundEmail) -> None:
    try:
        _reply_to_email(svc, profile, msg)
    except Exception:
        log.exception("email reply failed")


def _reply_to_email(svc: Services, profile: Profile, msg: InboundEmail) -> None:
    if svc.email_sender is None:
        log.error("inbound email received but RESEND_API_KEY is not configured")
        return
    # Email uses its own narrow, unambiguous phrase list (CONTRACTS "Inbound email"), not the SMS keywords.
    if msg.text and is_email_opt_out(msg.text):
        raw = " ".join(msg.text.split())[:60]
        svc.storage.set_email_unsubscribed(profile.user_id, True)
        svc.storage.insert_consent(
            profile.user_id,
            "email_unsubscribe",
            f'Replied "{raw}" by email from {msg.sender}: unsubscribed from Investing Brief emails.',
            DISCLAIMER_VERSION,
            channel_address=msg.sender.lower(),
        )
        confirmation = EMAIL_UNSUBSCRIBED_TEXT.format(app_base_url=svc.settings.app_base_url.rstrip("/"))
        svc.email_sender.send(
            to=msg.sender,
            subject=reply_subject(msg.subject),
            text=confirmation + "\n" + _email_footer(svc.settings),
            headers=threading_headers(msg),
        )
        return
    question = msg.text or msg.subject
    text = svc.assistant.respond(profile, "email", question).text
    svc.email_sender.send(
        to=msg.sender,
        subject=reply_subject(msg.subject),
        text=text + "\n" + _email_footer(svc.settings, profile.user_id),
        headers=threading_headers(msg),
    )


def handle_unknown_email(svc: Services, msg: InboundEmail) -> None:
    if svc.email_sender is None:
        return
    svc.email_sender.send(
        to=msg.sender,
        subject=reply_subject(msg.subject),
        text=(
            "Thanks for writing to Investing Brief. We couldn't match this address to a verified account, so we "
            f"can't answer by email. Sign in at {svc.settings.app_base_url.rstrip('/')} to use the web chat, or "
            "reply from the email address on your account.\n" + _email_footer(svc.settings)
        ),
        headers=threading_headers(msg),
    )


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------


class ChatRequest(BaseModel):
    user_id: uuid.UUID
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    reply: str
    disclaimer: str


def create_app(services: Services | None = None) -> FastAPI:
    state: dict[str, Any] = {"services": services}
    lock = threading.Lock()
    executor = ThreadPoolExecutor(max_workers=16, thread_name_prefix="chat-worker")

    def get_services() -> Services:
        if state["services"] is None:
            with lock:
                if state["services"] is None:
                    state["services"] = build_services(get_settings())
        return state["services"]

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        executor.shutdown(wait=True, cancel_futures=False)
        svc = state["services"]
        close = getattr(svc.storage, "close", None) if svc else None
        if close:
            close()

    app = FastAPI(title="Investing Brief chat", lifespan=lifespan)
    app.state.executor = executor
    app.state.get_services = get_services

    def require_service_secret(x_service_secret: Annotated[str | None, Header()] = None) -> None:
        if not _secret_matches(get_services().settings.chat_service_shared_secret, x_service_secret):
            raise HTTPException(status_code=403, detail="forbidden")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/chat", response_model=ChatResponse, dependencies=[Depends(require_service_secret)])
    def web_chat(req: ChatRequest) -> ChatResponse:
        svc = get_services()
        profile = svc.storage.get_profile(str(req.user_id))
        if profile is None:
            raise HTTPException(status_code=404, detail="unknown user")
        reply = svc.assistant.respond(profile, "web", req.message)
        return ChatResponse(reply=reply.text, disclaimer=DISCLAIMER_SHORT)

    @app.post("/webhooks/sms")
    async def sms_webhook(request: Request) -> Response:
        svc = get_services()
        form = await request.form()
        params = [(k, v) for k, v in form.multi_items() if isinstance(v, str)]
        url = public_request_url(
            request.headers,
            request.url.scheme,
            request.url.netloc,
            request.url.path,
            request.url.query,
            svc.settings.chat_public_base_url,
        )
        if not validate_signature(
            svc.settings.twilio_auth_token, url, params, request.headers.get("x-twilio-signature")
        ):
            log.warning("rejected SMS webhook with invalid Twilio signature")
            return Response(status_code=403)

        fields = dict(params)
        from_phone, body = fields.get("From", ""), fields.get("Body", "")
        # STOP/START/HELP must never be dropped or confirmed without being saved (SMS-003): on any failure or
        # timeout, answer 500 with no TwiML so Twilio retries or uses the fallback URL. Handling is idempotent.
        compliance = is_compliance_keyword(body)
        future: Future[str | None] = executor.submit(handle_sms, svc, from_phone, body)
        done, _pending = await asyncio.wait({asyncio.wrap_future(future)}, timeout=svc.settings.sms_sync_reply_seconds)
        if done:
            try:
                reply = future.result()
            except ConsentNotPersistedError:
                return Response(status_code=500)
            except Exception:
                if compliance:
                    log.exception("ALERT sms_keyword_failed: keyword handling raised; returning 500 so Twilio retries")
                    return Response(status_code=500)
                log.exception("SMS handling failed")
                reply = None
            return Response(twiml_message(reply), media_type="application/xml")
        if compliance:
            log.error("ALERT sms_keyword_timeout: keyword handling is still running; returning 500 so Twilio retries")
            return Response(status_code=500)

        def send_later(f: Future[str | None]) -> None:
            try:
                reply = f.result()
                if reply is None:
                    return
                if svc.sms_sender is None:
                    log.error("slow SMS reply dropped: Twilio REST credentials are not configured")
                    return
                svc.sms_sender.send(from_phone, reply)
            except Exception:
                log.exception("slow SMS reply failed")

        future.add_done_callback(send_later)
        return Response(twiml_message(None), media_type="application/xml")

    @app.post("/webhooks/email", status_code=202)
    def email_webhook(
        background: BackgroundTasks,
        payload: Annotated[dict[str, Any], Body()],
        x_webhook_secret: Annotated[str | None, Header()] = None,
        authorization: Annotated[str | None, Header()] = None,
    ) -> dict[str, str]:
        svc = get_services()
        expected = svc.settings.inbound_email_webhook_secret
        if not (
            _secret_matches(expected, x_webhook_secret)
            or _secret_matches(expected, _basic_auth_password(authorization))
        ):
            raise HTTPException(status_code=403, detail="forbidden")

        msg = parse_inbound(payload)
        own = {parseaddr(a)[1].lower() for a in (svc.settings.email_from, svc.settings.email_reply_to) if a}
        if looks_automated(msg, own):
            return {"status": "ignored"}
        if not msg.text and not msg.subject:
            return {"status": "ignored"}

        profile = svc.storage.get_profile_by_email(msg.sender, verified_only=True)
        if profile is None:
            if svc.settings.email_reply_unknown_senders:
                background.add_task(handle_unknown_email, svc, msg)
            return {"status": "unknown_sender"}
        background.add_task(handle_email, svc, profile, msg)
        return {"status": "accepted"}

    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
app = create_app()
