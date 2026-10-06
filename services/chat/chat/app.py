"""FastAPI entry point: Twilio SMS webhook, web chat proxy target, health check.

Brief emails are no-reply (PRD F8), so there is no inbound email endpoint."""

from __future__ import annotations

import asyncio
import hmac
import logging
import threading
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field

from chat.assistant import Assistant, sms_notice
from chat.claude_auth import ClaudeAuth
from chat.config import Settings, get_settings
from chat.db import PostgresStorage, Storage
from chat.keywords import ConsentNotPersistedError, handle_sms_keyword, is_compliance_keyword
from chat.policy import DISCLAIMER_SHORT
from chat.twilio import SmsSender, TwilioRestSender, public_request_url, twiml_message, validate_signature

log = logging.getLogger("chat")


@dataclass
class Services:
    settings: Settings
    storage: Storage
    assistant: Assistant
    sms_sender: SmsSender | None = None


def claude_auth(settings: Settings) -> ClaudeAuth:
    return ClaudeAuth(
        api_key=settings.anthropic_api_key,
        federation_rule_id=settings.anthropic_federation_rule_id,
        organization_id=settings.anthropic_organization_id,
        service_account_id=settings.anthropic_service_account_id,
        workspace_id=settings.anthropic_workspace_id,
    )


def build_services(settings: Settings) -> Services:
    import anthropic

    from chat.embeddings import VoyageEmbedder

    storage = PostgresStorage(settings.database_url)
    client = anthropic.Anthropic(**claude_auth(settings).client_kwargs(), timeout=60.0, max_retries=2)
    embedder = VoyageEmbedder(settings.voyage_api_key, settings.voyage_model) if settings.voyage_api_key else None
    sms_sender = (
        TwilioRestSender(settings.twilio_account_sid, settings.twilio_auth_token, settings.twilio_from_number)
        if settings.twilio_account_sid and settings.twilio_auth_token
        else None
    )
    return Services(
        settings=settings,
        storage=storage,
        assistant=Assistant(storage, client, settings, embedder=embedder),
        sms_sender=sms_sender,
    )


def _secret_matches(expected: str, provided: str | None) -> bool:
    return bool(expected) and provided is not None and hmac.compare_digest(expected.encode(), provided.encode())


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
            "investingbrief.ai: SMS chat isn't available yet - ask on the web at "
            f"{svc.settings.app_base_url.rstrip('/')}/chat."
        )

    profile = svc.storage.get_profile_by_phone(from_phone, verified_only=True)
    if profile is None:
        return sms_notice(
            "investingbrief.ai doesn't recognize this number. To chat by text, sign up or verify your phone at "
            f"{svc.settings.app_base_url.rstrip('/')}/settings."
        )
    if profile.sms_opted_out:
        return None
    if not body.strip():
        return sms_notice("Sorry, I can only read text messages.")
    return svc.assistant.respond(profile, "sms", body).text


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
        if state["services"] is None:
            # Services are built on first request; check the Claude sign-in now so a half-configured
            # Workload Identity stops the revision from starting.
            claude_auth(get_settings()).log_mode()
        yield
        executor.shutdown(wait=True, cancel_futures=False)
        svc = state["services"]
        close = getattr(svc.storage, "close", None) if svc else None
        if close:
            close()

    # No /docs, /redoc, or /openapi.json: the service is public on Cloud Run, and its API map is nobody's business.
    app = FastAPI(title="investingbrief.ai chat", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.executor = executor
    app.state.get_services = get_services

    def require_service_secret(x_service_secret: Annotated[str | None, Header()] = None) -> None:
        if not _secret_matches(get_services().settings.chat_service_shared_secret, x_service_secret):
            raise HTTPException(status_code=403, detail="forbidden")

    # Cloud Run reserves paths ending in "z" (its front end answers /healthz with 404), so /health is the
    # one to use there; /healthz stays for docker-compose and local checks.
    @app.get("/health")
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

    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
app = create_app()
