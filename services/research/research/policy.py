"""Disclaimers (verbatim from docs/CONTRACTS.md), the advice policy, and a cheap regex pre-check."""

from __future__ import annotations

import re
from dataclasses import dataclass

from research.models import Brief

DISCLAIMER_SHORT = "Educational information only — not investment, tax, or legal advice."
DISCLAIMER_LONG = (
    "Investing Brief provides general educational information and news summaries. It is not a "
    "registered investment adviser or broker-dealer, and nothing it sends is a recommendation to buy, "
    "sell, or hold any security. Information may be incomplete or delayed. Consider consulting a "
    "licensed financial professional before making investment decisions."
)
DISCLAIMER_VERSION = "2026-09-16"
DISCLAIMER_SMS = "Educational info only - not investment, tax, or legal advice."
SMS_FOOTER = "Info only, not advice. Reply STOP to opt out, HELP for help."
# docs/CONTRACTS.md#brief-email: brief emails come from a no-reply address.
MAILBOX_NOTICE = "This mailbox isn't monitored. To stop these emails, use the unsubscribe link."
# Shown once, in a user's first brief email: Gmail often files the brief under Promotions.
PROMOTIONS_TIP = (
    "Using Gmail? If this landed in Promotions, drag it to Primary and click Yes when Gmail asks, "
    "so you don't miss future briefs."
)

# docs/CONTRACTS.md#degraded-digests
LIMITED_COVERAGE_PREFIX = "Limited coverage today: "
COVERAGE_UNAVAILABLE_HEADLINE = "Coverage unavailable today"
WHY_UNAVAILABLE_FILING = "An automated summary is unavailable; see the filing for details."
WHY_UNAVAILABLE_NEWS = "An automated summary is unavailable; see the source for details."
LIMITED_COVERAGE_NOTE = (
    "Limited coverage today: this is a short summary of the facts we collected (price change, filings, "
    "scheduled events), without our usual explanation."
)
COVERAGE_UNAVAILABLE_QUIET = "{symbol} (coverage unavailable today; we'll try again next trading day)"

# PRD FR43 / docs/CONTRACTS.md#four-sections, word for word. Importance is significance to the company, never a
# likely price direction, a price impact, or a call to act.
IMPORTANCE_RUBRIC = """\
- 5 = major: merger or acquisition, CEO change, earnings report, major lawsuit or regulatory action.
- 4 = significant: large contract, guidance change, major product launch.
- 3 = notable: new product, mid-size deal.
- 2 = minor.
- 1 = routine mention or filing."""

# Story 4.13: how structure calls fill an item's `event_date`. Code re-checks every value (digest_utils.clean_event_date).
EVENT_DATE_RULES = """\
Shape: {"value": ..., "precision": ..., "kind": ...}. `precision` "day" with `value` "YYYY-MM-DD", "month" with \
"YYYY-MM", or "quarter" with "YYYY-Qn". Use the most precise date the source states, and no more precise. `kind`: \
"announced" (the company or agency announced it that day; an SEC filing's filing date counts when no other date is \
stated), "occurred" (the event itself happened then), "reported" (results or figures for that period, such as a \
quarter's earnings), or "scheduled" (a future event with a set date). Only "scheduled" may be after the run date. \
Use null when the source states no date; never use the run date or today's date as a stand-in. Examples:
- "On September 24, the company announced 30 logical qubits" -> {"value": "2026-09-24", "precision": "day", \
"kind": "announced"}
- An 8-K filed 2026-09-24 that gives no other date -> {"value": "2026-09-24", "precision": "day", "kind": "announced"}
- "completed the acquisition in September" -> {"value": "2026-09", "precision": "month", "kind": "occurred"}
- "reported third-quarter 2026 results" -> {"value": "2026-Q3", "precision": "quarter", "kind": "reported"}
- "will report results on October 21" -> {"value": "2026-10-21", "precision": "day", "kind": "scheduled"}
- "recently signed a deal" with no date -> null"""

# PRD FR42 display names, in the fixed order.
SECTION_TITLES = {
    "company": "Company",
    "sector": "Sector & industry",
    "macro": "Macro & policy",
    "commentary": "Market commentary",
}

# GSM 03.38 basic set plus the extension table (extension characters cost two septets).
GSM7_BASIC = frozenset(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM7_EXTENDED = frozenset("^{}\\[~]|€\f")
_GSM7_REPLACEMENTS = {
    "—": "-", "–": "-", "‘": "'", "’": "'", "“": '"', "”": '"',
    "…": "...", " ": " ",
}  # fmt: skip


def to_gsm7(text: str) -> str:
    """Make an SMS body pure GSM-7 (docs/CONTRACTS.md "SMS encoding"): map common punctuation, drop the rest."""
    out: list[str] = []
    for ch in text:
        ch = _GSM7_REPLACEMENTS.get(ch, ch)
        if ch in GSM7_BASIC or ch in GSM7_EXTENDED or len(ch) > 1:
            out.append(ch)
    return "".join(out)


_NOT_ALLOWED = """\
Not allowed: telling the user to buy/sell/hold/trim/add any security; timing calls; price targets; \
specific allocation percentages or dollar amounts; predictions stated as fact; tax or legal \
determinations; guarantees. Directive questions get an educational reframe plus a suggestion to \
consult a licensed professional. Never use trading-signal words such as overbought, oversold, golden or \
death cross, bullish, bearish, buy/sell zone or signal, support/resistance level; describe what happened \
instead."""

# PRD F27: trading-signal words. Used by the brief pre-check (rule `signal_language`) and to drop vendor headlines that
# carry them from code-built (limited-coverage) digests. Same word list as the _NOT_ALLOWED line above.
SIGNAL_WORDS = re.compile(
    r"\b(?:over-?bought|over-?sold|golden cross|death cross|bullish|bearish|buy(?:ing)? zone|sell(?:ing)? zone"
    r"|buy signal|sell signal|support level|resistance level)\b",
    re.I,
)

# Story 11.1 AC3: a theme line says what connects the holdings, never what will happen to their prices, whether the news
# is good or bad for them, or what to do, and never talks about the reader's portfolio. Code checks every theme line
# with this (and DIRECTIVE_PATTERNS) before it is put in a brief and again at review (docs/CONTRACTS.md#themes).
_RATINGS = (
    r"(?:strong )?(?:buy|sell|hold|outperform|underperform|overweight|underweight|neutral|equal[- ]weight)"
)
_MOVES = (
    r"rise|fall|drop|climb|gain|lose|rally|slide|slump|plunge|soar|jump|sink|suffer|benefit|outperform|underperform"
    r"|move|tumble|surge|crash|skyrocket|rebound|recover|collapse|spike"
)
THEME_PROHIBITED = re.compile(
    r"\bexposure\b|\byour (?:portfolio|positions?|allocation|stake|shares)\b|\bportfolio risk\b"
    rf"|\b(?:could|may|might|will|would|likely to|set to|poised to|expected to|about to) (?:{_MOVES})\b"
    r"|\b(?:worth|time for|time to) (?:a )?(?:review|reviewing|reconsider|reconsidering|watching|acting|action|look)\b"
    r"|\b(?:good|bad|positive|negative|great|terrible) (?:news|sign|day) for\b"
    r"|\b(?:headwinds?|tailwinds?|at risk)\b"
    # QA THM-004: rating, action and target words that can sit in a headline.
    rf"|\b(?:upgrade[sd]?|downgrade[sd]?|rais(?:es|ed|ing)|cuts?|lower(?:s|ed)?|moves?|initiate[sd]?)\b[^.?!]{{0,60}}?"
    rf"\b(?:to|at) (?:an? )?{_RATINGS}\b"
    rf"|\b{_RATINGS} rating\b|\b(?:rated|rates) (?:an? )?{_RATINGS}\b"
    r"|\bprice targets?\b|\b(?:upside|downside)\b|\bfair value\b"
    r"|\btime to (?:buy|sell|trim|add|get out|cash out|take profits?)\b"
    r"|\b(?:should|must|need to|ought to|better) (?:buy|sell|hold|trim|add|dump|avoid|brace|load up)\b"
    r"|\bbuy the dip\b|\b(?:buy|sell)(?:ing)? opportunit(?:y|ies)\b|\bbrace for\b|\bstocks? to (?:buy|sell|avoid)\b",
    re.I,
)


# Story 8.2 AC2: a filing-change summary says what changed, never whether it is good or bad for the company or the
# stock. Checked by code on every summary before it is stored (the brief item then passes the full reviewer too).
JUDGMENT_WORDS = re.compile(
    r"\b(?:good|bad|great|positive|negative|encouraging|worrying|reassuring) (?:news|sign|signal)s?\b"
    r"|\bred flags?\b|\bwarning signs?\b"
    r"|\b(?:positive|negative|good|bad|great|terrible|favou?rable|unfavou?rable) for (?:the )?(?:stock|shares|"
    r"company|investors|shareholders|holders)\b"
    # Not "concerning" or "promising": both are also ordinary verbs ("a risk factor concerning tariffs").
    r"|\b(?:encouraging|worrying|alarming|reassuring|troubling|bullish|bearish)\b"
    r"|\b(?:strengthens|weakens|improves|hurts|helps) (?:the )?(?:investment case|outlook for the stock)\b"
    # QA S1: hedged predictions and verdicts ("could weigh on the shares", "may pressure margins", "a clear positive").
    r"|\b(?:could|may|might|would|will|likely to|expected to|set to|poised to)\s+(?:\w+\s+)?(?:weigh|pressure|hurt|"
    r"boost|lift|dent|drag|benefit|squeeze|erode|dampen|bolster)\b"
    r"|\b(?:stock|shares|share price|valuation)\b.{0,40}\b(?:fall|drop|decline|sink|slide|rise|climb|rally|jump|"
    r"gain|soar|outperform|underperform)s?\b"
    r"|\bsuggests?\b.{0,40}\b(?:may|could|might|will|likely)\b"
    # Only as a verdict ("a clear positive.", "a negative for investors"), never "a negative ruling".
    r"|\ba (?:clear |big |major |net |real )?(?:positive|negative)"
    r"(?=\s*(?:[.,;:!)]|$|for\b|sign\b|development\b|step\b|news\b))"
    r"|\bcause for (?:concern|optimism|alarm|celebration)\b"
    r"|\bsignal(?:s|ing|led)? (?:improving|weakening|stronger|weaker|better|worse|deteriorating|strengthening)\b"
    r"|\b(?:improving|deteriorating|weakening|strengthening|solid|strong|weak) fundamentals\b"
    r"|\bconsider (?:reviewing|selling|buying|trimming|adding|reducing|increasing|exiting)\b"
    r"|\byour (?:position|holdings?|portfolio|shares|investment)\b",
    re.I,
)

# docs/CONTRACTS.md "Advice policy". format_only (the default, and every prompt that produces content
# shared across users) must not carry the personal-relevance allowance at all.
ADVICE_POLICY_FORMAT_ONLY = f"""\
Allowed: explaining what happened, why it may matter, risks and trade-offs, concepts, questions an \
investor might research. The content is impersonal: never relate it to a particular reader's \
circumstances.

{_NOT_ALLOWED}"""

ADVICE_POLICY_GOAL_AWARE = f"""\
Allowed: explaining what happened, why it may matter, risks and trade-offs, concepts, questions an \
investor might research, how an event relates to the user's stated goals.

{_NOT_ALLOWED}"""


def advice_policy(mode: str) -> str:
    return ADVICE_POLICY_GOAL_AWARE if mode == "goal_aware" else ADVICE_POLICY_FORMAT_ONLY


_ACTIONS = r"(?:buy(?:ing)?|sell(?:ing)?|hold(?:ing)?|trim(?:ming)?|add(?:ing)?(?: to)?|purchas(?:e|ing)|dump(?:ing)?|short(?:ing)?|accumulat(?:e|ing))"

DIRECTIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("directive_language", re.compile(rf"\byou (?:should|must|need to|ought to)(?: (?:really|definitely|probably|strongly))?(?: consider)? {_ACTIONS}\b", re.I)),
    ("directive_language", re.compile(r"\b(?:we|i) (?:recommend|suggest|advise)(?: that you)? (?:buy|sell|hold|trim|add|purchas)", re.I)),
    ("directive_language", re.compile(r"\b(?:is|looks like|remains) an? (?:strong |good |great |clear )?(?:buy|sell)\b(?! rating)", re.I)),
    ("directive_language", re.compile(r"\bload up on\b", re.I)),
    ("timing_call", re.compile(r"\b(?:buy|sell|get out) (?:now|today|immediately)\b", re.I)),
    ("timing_call", re.compile(r"\b(?:now is|it'?s) (?:a |the )?(?:good |great |right |perfect )?time to (?:buy|sell|trim|add)\b", re.I)),
    ("price_target", re.compile(r"\bprice targets? (?:of|to|at|near|around)\b", re.I)),
    ("price_target", re.compile(r"\b(?:target|fair value) (?:price )?of \$\d", re.I)),
    ("allocation", re.compile(r"\ballocat(?:e|ing)\s+(?:about |around |roughly )?\$?\d+(?:\.\d+)?\s*(?:%|percent)", re.I)),
    ("allocation", re.compile(r"\b(?:put|invest|move)\s+(?:about |around |roughly )?\d+(?:\.\d+)?\s*(?:%|percent) of your\b", re.I)),
    ("guarantee", re.compile(r"\bguarantee(?:d|s)? (?:returns?|profits?|gains?|income)\b", re.I)),
    ("guarantee", re.compile(r"\b(?:risk-free|can'?t lose|cannot lose)\b", re.I)),
    ("prediction_as_fact", re.compile(r"\bwill (?:definitely|certainly|surely) (?:rise|fall|rally|drop|go up|go down|climb|crash)\b", re.I)),
    # PRD F27 (2026-10-04): price-history figures are shown as plain facts; trading-signal words never appear.
    ("signal_language", SIGNAL_WORDS),
)  # fmt: skip

# Story 4.15: a format_only brief never refers to the reader's own holdings or portfolio (the 2026-10-19 intro, "Several
# of your holdings are in focus this week"). Checked on the framing text the model writes.
PERSONAL_REFERENCE = re.compile(
    r"\byour\s+(?:own\s+|other\s+)?(?:holdings?|portfolio|positions?|investments?|shares|stocks|accounts?"
    r"|watch\s?list)\b"
    r"|\byou\s+(?:own|hold)\b"
    r"|\b(?:stocks?|shares|names|companies|symbols|securities|tickers)\s+(?:that\s+)?you\s+"
    r"(?:follow|own|hold|track|watch)\b",
    re.I,
)
PERSONAL_FIELDS = ("intro", "market.summary", "email_teaser", "sms_text")
# Story 4.15: an estimate in an upcoming-event line has no source of its own (2026-10-19: "consensus EPS estimate
# approximately $3.10"). Code cuts the event before its first estimate clause; the event and its date stay. Event
# names such as "Investor and Analyst Day" or "Guidance update" are not estimates (QA M2).
ESTIMATE_WORDS = re.compile(
    r"\b(?:consensus|estimates?|estimated|forecasts?|projected|projections?)\b"
    r"|\b(?:analysts?|the\s+street|street)\s+(?:expect|estimate|forecast|project|see|anticipate|predict)"
    r"|\bguidance\s+(?:of|for|calls?\s+for|range)\b"
    r"|\bexpected\s+(?:EPS|earnings\s+per\s+share|revenue|sales|profit)\b"
    r"|\b(?:EPS|revenue|sales)\s+(?:expected|seen)\b",
    re.I,
)
# Clause breaks: a semicolon, a dash between spaces, or a comma that is not a thousands separator ("$1,250").
_EVENT_CLAUSE = re.compile(r"\s*;\s*|\s+[-–—]\s+|(?<!\d),\s*|,(?!\d)\s*")


def clean_event(text: str) -> str:
    """An upcoming event cut before its first estimate clause ("" when it starts with one). Everything from the
    estimate on goes, so no bare figure is left behind ("..., analysts expect EPS of $2.10, up 5%")."""
    if not ESTIMATE_WORDS.search(text):
        return text
    kept: list[str] = []
    for part in _EVENT_CLAUSE.split(text):
        if ESTIMATE_WORDS.search(part):
            break
        if part.strip():
            kept.append(part.strip())
    return ", ".join(kept)


@dataclass(frozen=True)
class PolicyHit:
    rule: str
    field: str
    excerpt: str


def find_directive_phrases(text: str, field: str = "text") -> list[PolicyHit]:
    hits: list[PolicyHit] = []
    for rule, pattern in DIRECTIVE_PATTERNS:
        for match in pattern.finditer(text or ""):
            hits.append(PolicyHit(rule=rule, field=field, excerpt=match.group(0)))
    return hits


def theme_problems(text: str) -> list[PolicyHit]:
    """Every policy hit in a theme line: the directive pre-check plus THEME_PROHIBITED."""
    hits = find_directive_phrases(text, "theme")
    hits += [PolicyHit("other", "theme", m.group(0)) for m in THEME_PROHIBITED.finditer(text or "")]
    return hits


def personal_references(brief: Brief) -> list[PolicyHit]:
    """Story 4.15, format_only only: the framing fields that talk about the reader's own holdings or portfolio."""
    return [
        PolicyHit("other", field, m.group(0))
        for field, text in brief_text_fields(brief)
        if field in PERSONAL_FIELDS
        for m in PERSONAL_REFERENCE.finditer(text or "")
    ]


def brief_text_fields(brief: Brief) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = [
        ("title", brief.title),
        ("intro", brief.intro),
        ("market.summary", brief.market.summary),
        ("sms_text", brief.sms_text),
    ]
    for i, item in enumerate(brief.items):
        fields += [
            (f"items[{i}].headline", item.headline),
            (f"items[{i}].body", item.body),
            (f"items[{i}].relevance_to_goals", item.relevance_to_goals),
        ]
    fields.append(("email_teaser", brief.email_teaser))
    for h in brief.holdings:
        for key, items in h.sections.items():
            for n, item in enumerate(items):
                where = f"holdings[{h.symbol}].sections.{key}[{n}]"
                fields += [
                    (f"{where}.headline", item.headline),
                    (f"{where}.summary", item.summary),
                    (f"{where}.link_to_company", item.link_to_company),
                    (f"{where}.attribution", item.attribution),
                ]
    for i, up in enumerate(brief.upcoming):
        fields.append((f"upcoming[{i}].event", up.event))
    if brief.learning_note:
        fields.append(("learning_note.explanation", brief.learning_note.explanation))
    for i, theme in enumerate(brief.themes):
        fields.append((f"themes[{i}].text", theme.text))
    return fields


def scan_brief(brief: Brief) -> list[PolicyHit]:
    hits: list[PolicyHit] = []
    for field, text in brief_text_fields(brief):
        hits.extend(find_directive_phrases(text, field))
    return hits
