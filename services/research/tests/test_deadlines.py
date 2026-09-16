"""Stage deadlines (PRD C7): batch wait cutoff, real-time completion, and what happens past the deadline.

Uses a fake clock, a fake Batches client, and a fake streaming Messages client; no network.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

from research.agents.claude_client import ClaudeClient, DeadlineMissedError, LLMRequest
from research.agents.composer import compose
from research.agents.reviewer import review
from research.config import FALLBACK_BETA
from research.deliver.deliverer import deliver
from tests.helpers import (
    RUN_DATE,
    USER_ID,
    FakeSenders,
    good_brief,
    make_settings,
    profile,
    seeded_storage,
)

ET = ZoneInfo("America/New_York")
COMPOSE_DEADLINE = datetime(2026, 9, 16, 6, 15, tzinfo=ET)
REVIEW_DEADLINE = datetime(2026, 9, 16, 6, 50, tzinfo=ET)


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.advance(seconds)


def _message(text: str, stop_reason: str = "end_turn"):
    usage = NS(
        input_tokens=10,
        output_tokens=5,
        cache_read_input_tokens=0,
        cache_creation_input_tokens=0,
        iterations=None,
    )
    return NS(
        stop_reason=stop_reason,
        content=[NS(type="text", text=text, citations=None)],
        model="claude-opus-5",
        usage=usage,
        stop_details=None,
    )


class _Stream:
    def __init__(self, msg) -> None:
        self._msg = msg

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get_final_message(self):
        return self._msg


class FakeMessages:
    """Real-time calls. `reply(kwargs)` returns the text; each call costs `seconds_per_call` on the fake clock."""

    def __init__(self, clock: FakeClock, reply, seconds_per_call: float = 30.0) -> None:
        self.clock = clock
        self.reply = reply
        self.seconds_per_call = seconds_per_call
        self.requests: list[dict] = []

    def stream(self, **kwargs):
        self.requests.append(kwargs)
        self.clock.advance(self.seconds_per_call)
        return _Stream(_message(self.reply(kwargs)))


class _AsyncIter:
    def __init__(self, items) -> None:
        self._items = list(items)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._items:
            raise StopAsyncIteration
        return self._items.pop(0)


class FakeBatches:
    """Ends after `polls_to_finish` retrieves (None: never, until canceled). Results are `done` items."""

    def __init__(self, done: dict[str, str], polls_to_finish: int | None) -> None:
        self.done = done
        self.polls_to_finish = polls_to_finish
        self.created: list[dict] | None = None
        self.canceled = False
        self.retrieves = 0

    async def create(self, requests):
        self.created = requests
        return NS(id="msgbatch_1", processing_status="in_progress")

    async def retrieve(self, batch_id):
        self.retrieves += 1
        finished = self.canceled or (
            self.polls_to_finish is not None and self.retrieves >= self.polls_to_finish
        )
        status = "ended" if finished else "in_progress"
        return NS(
            id=batch_id, processing_status=status, request_counts=NS(processing=1, succeeded=0, errored=0)
        )

    async def cancel(self, batch_id):
        self.canceled = True

    async def results(self, batch_id):
        return _AsyncIter(
            NS(custom_id=cid, result=NS(type="succeeded", message=_message(text)))
            for cid, text in self.done.items()
        )


def make_client(clock, batches, messages, **settings):
    sdk = NS(beta=NS(messages=messages), messages=NS(batches=batches))
    values = {"batch_poll_initial_seconds": 60.0, "batch_poll_max_seconds": 120.0, "llm_sync_concurrency": 1}
    values.update(settings)
    return ClaudeClient(make_settings(**values), client=sdk, clock=clock, sleep=clock.sleep)


def req() -> LLMRequest:
    return LLMRequest(model="claude-opus-5", system="SYSTEM", user="hello", max_tokens=1000)


# ---------------------------------------------------------------------------
# Client level
# ---------------------------------------------------------------------------
async def test_a_batch_completes_before_deadline() -> None:
    clock = FakeClock(datetime(2026, 9, 16, 6, 0, tzinfo=ET))
    batches = FakeBatches({"compose-a": "A", "compose-b": "B"}, polls_to_finish=3)
    messages = FakeMessages(clock, reply=lambda kw: "unused")
    client = make_client(clock, batches, messages)

    out = await client.run_batch(
        {"compose-a": req(), "compose-b": req()}, tag="compose", deadline=COMPOSE_DEADLINE
    )

    assert {cid: r.text for cid, r in out.items()} == {"compose-a": "A", "compose-b": "B"}
    assert not batches.canceled and messages.requests == []
    report = client.reports[-1]
    assert (report.batch_succeeded, report.sync_fallbacks, report.missed) == (2, 0, [])


async def test_b_partial_batch_rest_finished_synchronously_before_deadline() -> None:
    clock = FakeClock(datetime(2026, 9, 16, 6, 0, tzinfo=ET))
    batches = FakeBatches({"compose-a": "A from batch"}, polls_to_finish=None)
    messages = FakeMessages(clock, reply=lambda kw: "sync result", seconds_per_call=45.0)
    client = make_client(clock, batches, messages)
    reqs = {"compose-a": req(), "compose-b": req(), "compose-c": req()}

    out = await client.run_batch(reqs, tag="compose", deadline=COMPOSE_DEADLINE)

    cutoff = COMPOSE_DEADLINE - timedelta(seconds=600)  # batch_fallback_margin_minutes default
    assert batches.canceled
    assert all(s <= 120.0 for s in clock.sleeps)
    assert out["compose-a"].text == "A from batch"
    assert out["compose-b"].text == out["compose-c"].text == "sync result"
    assert len(messages.requests) == 2
    assert all(r["fallbacks"] == "default" and r["betas"] == [FALLBACK_BETA] for r in messages.requests)
    assert cutoff < clock.now <= COMPOSE_DEADLINE
    report = client.reports[-1]
    assert (report.canceled, report.batch_succeeded, report.sync_fallbacks, report.sync_succeeded) == (
        True,
        1,
        2,
        2,
    )
    assert report.missed == [] and report.errors == []


async def test_c_deadline_passes_during_sync_fallback() -> None:
    clock = FakeClock(datetime(2026, 9, 16, 6, 0, tzinfo=ET))
    batches = FakeBatches({}, polls_to_finish=None)
    # Each real-time call takes 7 minutes; the cutoff is 06:05, so the first ends 06:12 and the second 06:19.
    messages = FakeMessages(clock, reply=lambda kw: "late", seconds_per_call=420.0)
    client = make_client(clock, batches, messages)
    reqs = {"compose-a": req(), "compose-b": req(), "compose-c": req()}

    out = await client.run_batch(reqs, tag="compose", deadline=COMPOSE_DEADLINE)

    assert out["compose-a"].text == "late"
    assert isinstance(out["compose-b"], DeadlineMissedError)  # finished after 06:15
    assert isinstance(out["compose-c"], DeadlineMissedError)  # never started
    assert len(messages.requests) == 2
    assert client.reports[-1].missed == ["compose-b", "compose-c"]


async def test_inside_reserve_window_skips_batch_and_after_deadline_calls_nothing() -> None:
    clock = FakeClock(datetime(2026, 9, 16, 6, 8, tzinfo=ET))
    batches = FakeBatches({}, polls_to_finish=None)
    messages = FakeMessages(clock, reply=lambda kw: "sync")
    client = make_client(clock, batches, messages)
    out = await client.run_batch({"compose-a": req()}, tag="compose", deadline=COMPOSE_DEADLINE)
    assert batches.created is None and out["compose-a"].text == "sync"

    clock.now = datetime(2026, 9, 16, 6, 16, tzinfo=ET)
    out = await client.run_batch({"compose-b": req()}, tag="compose", deadline=COMPOSE_DEADLINE)
    assert isinstance(out["compose-b"], DeadlineMissedError) and str(out["compose-b"]) == "deadline"
    assert len(messages.requests) == 1


# ---------------------------------------------------------------------------
# Stage level: nothing is delivered when deadlines are missed
# ---------------------------------------------------------------------------
async def test_c_compose_past_deadline_marks_brief_failed_and_nothing_is_delivered() -> None:
    storage = seeded_storage()
    clock = FakeClock(datetime(2026, 9, 16, 6, 0, tzinfo=ET))
    batches = FakeBatches({}, polls_to_finish=None)
    messages = FakeMessages(clock, reply=lambda kw: good_brief().model_dump_json(), seconds_per_call=1200.0)
    client = make_client(clock, batches, messages)

    await compose(
        storage, client, make_settings(), RUN_DATE, [profile()], use_batch=True, deadline=COMPOSE_DEADLINE
    )

    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "failed"
    assert record.review_notes["compose_failure"] == "deadline_missed"

    senders = FakeSenders()
    report = await deliver(
        storage,
        make_settings(sms_enabled=True),
        [profile()],
        now=datetime(2026, 9, 16, 12, tzinfo=UTC),
        senders=senders,
    )
    assert senders.sent == [] and report.sent == []

    # A later rerun (e.g. with --no-batch) retries failed briefs instead of skipping them.
    clock.now = datetime(2026, 9, 16, 5, 0, tzinfo=ET)
    messages.seconds_per_call = 5.0
    await compose(storage, client, make_settings(), RUN_DATE, [profile()], use_batch=False)
    assert storage.get_brief(USER_ID, RUN_DATE).status == "draft"


async def test_c_review_past_deadline_stays_pending_draft_and_undelivered() -> None:
    storage = seeded_storage()
    brief = good_brief()
    storage.upsert_brief(USER_ID, RUN_DATE, title=brief.title, items=brief.model_dump(mode="json"))
    clock = FakeClock(datetime(2026, 9, 16, 6, 30, tzinfo=ET))
    batches = FakeBatches({}, polls_to_finish=None)
    messages = FakeMessages(
        clock, reply=lambda kw: '{"passed": true, "violations": [], "summary": "ok"}', seconds_per_call=1500.0
    )
    client = make_client(clock, batches, messages)

    result = await review(
        storage, client, make_settings(), RUN_DATE, [profile()], use_batch=True, deadline=REVIEW_DEADLINE
    )

    assert result == {USER_ID: "pending"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert (record.status, record.review_status, record.html) == ("draft", "pending", None)
    assert "deadline" in record.review_notes["first"]["summary"]
    assert clock.now > REVIEW_DEADLINE

    senders = FakeSenders()
    await deliver(
        storage,
        make_settings(sms_enabled=True),
        [profile()],
        now=datetime(2026, 9, 16, 12, tzinfo=UTC),
        senders=senders,
    )
    assert senders.sent == []


async def test_manual_compose_without_deadline() -> None:
    storage = seeded_storage()
    clock = FakeClock(datetime(2026, 9, 16, 9, 0, tzinfo=ET))  # well past 06:15
    batches = FakeBatches({}, polls_to_finish=None)
    messages = FakeMessages(clock, reply=lambda kw: good_brief().model_dump_json())
    client = make_client(clock, batches, messages)
    out = await compose(storage, client, make_settings(), RUN_DATE, [profile()], use_batch=False)
    assert USER_ID in out and batches.created is None
