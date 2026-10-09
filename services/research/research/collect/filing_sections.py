"""Story 8.2: split a 10-K or 10-Q into its standard sections and find the passages that changed between two filings.

Code does this part, so the model only ever sees the changed passages and the tokens per filing stay bounded
(docs/CONTRACTS.md#filing-changes). No network and no model here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from html.parser import HTMLParser

from research.models import FilingChangeKind, FilingSectionKey

# The sections compared, in this order (PRD Story 8.2 AC4: at least these three).
SECTION_KEYS: tuple[FilingSectionKey, ...] = ("risk_factors", "legal_proceedings", "mdna")
SECTION_NAMES: dict[FilingSectionKey, str] = {
    "risk_factors": "Risk Factors",
    "legal_proceedings": "Legal Proceedings",
    "mdna": "Management's Discussion and Analysis",
}
_SECTION_TITLE_PATTERNS: tuple[tuple[FilingSectionKey, re.Pattern[str]], ...] = (
    ("risk_factors", re.compile(r"risk\s+factors", re.I)),
    ("legal_proceedings", re.compile(r"legal\s+proceedings", re.I)),
    ("mdna", re.compile(r"management.{0,3}s\s+discussion\s+and\s+analysis", re.I)),
)

# A heading line starts with "Item 1A." (any of 1-16, optionally lettered) or "PART II". Both end the section before.
_ITEM_HEADING = re.compile(r"^item\s*(\d{1,2}[a-c]?)\b\s*[.:\-–—]?\s*(.*)$", re.I)
_PART_HEADING = re.compile(r"^part\s+(?:i{1,3}|iv)\b", re.I)
MAX_HEADING_CHARS = 160

# Paragraphs shorter than this many words are table cells, page numbers or captions, not disclosure text.
MIN_PARAGRAPH_WORDS = 8
# A changed paragraph is paired with a removed one when they are at least this similar.
PAIR_MIN_RATIO = 0.6
# Pairing compares every added paragraph with every removed one; past this many pairs, the rest stay added/removed.
MAX_PAIR_COMPARISONS = 6000
# Size limits for the model's input (about 4 characters per token).
MAX_PASSAGE_CHARS = 1500
MAX_SECTION_CHARS = 20_000

_BLOCK_TAGS = frozenset(
    {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article", "td", "th",
     "ul", "ol", "dd", "dt", "blockquote", "pre", "hr", "title"}
)  # fmt: skip
_CELL_TAGS = frozenset({"td", "th"})
_SKIP_TAGS = frozenset({"script", "style", "head", "ix:header"})


class _TextExtractor(HTMLParser):
    """Visible text, one line per block element. Inline XBRL's hidden header (`ix:header`) is skipped."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP_TAGS:
            self._skip += 1
        elif tag in _CELL_TAGS:
            self.parts.append(" ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS and tag not in _CELL_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS and tag not in _CELL_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def document_lines(document: str) -> list[str]:
    """A filing document (HTML or plain text) as non-empty lines of visible text with single spaces."""
    if "<" in document[:2000] and re.search(r"<(?:html|body|div|p|table)\b", document[:20000], re.I):
        parser = _TextExtractor()
        parser.feed(document)
        parser.close()
        text = "".join(parser.parts)
    else:
        text = document
    lines = []
    for raw in text.replace("\r", "\n").split("\n"):
        line = " ".join(raw.replace("\xa0", " ").split())
        if line:
            lines.append(line)
    return lines


@dataclass
class Section:
    key: FilingSectionKey
    title: str  # the heading as the filing writes it, e.g. "Item 1A. Risk Factors"
    paragraphs: list[str]


def _heading(lines: list[str], i: int) -> tuple[str, FilingSectionKey | None] | None:
    """(title, key) when line i is an Item or Part heading. The title may sit on the next line ("Item 1A." / "Risk
    Factors" in separate cells). key is None for headings of other sections."""
    line = lines[i]
    if len(line) > MAX_HEADING_CHARS:
        return None
    if _PART_HEADING.match(line):
        return line, None
    match = _ITEM_HEADING.match(line)
    if not match:
        return None
    name = match.group(2).strip()
    if not name and i + 1 < len(lines) and len(lines[i + 1]) <= MAX_HEADING_CHARS:
        name = lines[i + 1]
    title = f"Item {match.group(1).upper()}. {name}".strip() if name else line
    for key, pattern in _SECTION_TITLE_PATTERNS:
        if pattern.search(name):
            return title, key
    return title, None


def split_sections(lines: list[str]) -> dict[FilingSectionKey, Section]:
    """The Risk Factors, Legal Proceedings and MD&A sections. A section runs from its heading to the next Item or Part
    heading. A filing lists each heading in its table of contents too, so of all the places a heading appears, the
    one with the most text under it wins."""
    headings = [(i, h) for i in range(len(lines)) if (h := _heading(lines, i)) is not None]
    best: dict[FilingSectionKey, Section] = {}
    for n, (start, (title, key)) in enumerate(headings):
        if key is None:
            continue
        end = headings[n + 1][0] if n + 1 < len(headings) else len(lines)
        body = [line for line in lines[start + 1 : end] if line != title.split(". ", 1)[-1]]
        paragraphs = [p for p in body if len(p.split()) >= MIN_PARAGRAPH_WORDS and re.search(r"[a-z]", p)]
        current = best.get(key)
        if current is None or sum(map(len, paragraphs)) > sum(map(len, current.paragraphs)):
            best[key] = Section(key=key, title=title, paragraphs=paragraphs)
    return {k: s for k, s in best.items() if s.paragraphs}


def _norm(text: str) -> str:
    text = text.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return " ".join(text.split())


_FIGURES = re.compile(r"\$?\d[\d,.]*%?")


def _mask_figures(norm: str) -> str:
    return _FIGURES.sub("#", norm)


@dataclass
class Passage:
    """One changed passage the model may cite. `new` is the text in the new filing, `prior` in the earlier one."""

    id: int
    section: FilingSectionKey
    kind: FilingChangeKind
    new: str = ""
    prior: str = ""

    def as_prompt(self) -> dict[str, object]:
        out: dict[str, object] = {"id": self.id, "kind": self.kind}
        if self.new:
            out["new_filing_text"] = self.new
        if self.prior:
            out["prior_filing_text"] = self.prior
        return out


@dataclass
class SectionDiff:
    key: FilingSectionKey
    new_title: str
    prior_title: str
    passages: list[Passage] = field(default_factory=list)
    figures_only_updates: int = 0
    truncated: bool = False


def _clip(text: str) -> str:
    return text if len(text) <= MAX_PASSAGE_CHARS else text[: MAX_PASSAGE_CHARS - 1].rstrip() + "…"


def diff_section(new: Section, prior: Section, next_id: int) -> SectionDiff:
    """Paragraphs only in the new filing (added), only in the prior one (removed), and similar pairs (changed).
    Paragraphs where only figures or dates differ (the usual quarter-to-quarter update) are counted, not passed on."""
    new_norms = {_norm(p) for p in new.paragraphs}
    prior_norms = {_norm(p) for p in prior.paragraphs}
    added = [p for p in dict.fromkeys(new.paragraphs) if _norm(p) not in prior_norms]
    removed = [p for p in dict.fromkeys(prior.paragraphs) if _norm(p) not in new_norms]

    figures_only = 0
    removed_by_mask: dict[str, list[str]] = {}
    for p in removed:
        removed_by_mask.setdefault(_mask_figures(_norm(p)), []).append(p)
    still_added = []
    for p in added:
        twins = removed_by_mask.get(_mask_figures(_norm(p)))
        if twins:
            twins.pop()
            figures_only += 1
        else:
            still_added.append(p)
    still_removed = [p for ps in removed_by_mask.values() for p in ps]
    still_removed.sort(key=removed.index)

    pairs: list[tuple[str, str]] = []
    comparisons = 0
    unpaired_removed = list(still_removed)
    only_added = []
    for p in still_added:
        best, best_ratio = None, PAIR_MIN_RATIO
        for r in unpaired_removed:
            if comparisons >= MAX_PAIR_COMPARISONS:
                break
            comparisons += 1
            matcher = SequenceMatcher(None, _norm(p), _norm(r), autojunk=False)
            if matcher.real_quick_ratio() < best_ratio or matcher.quick_ratio() < best_ratio:
                continue
            ratio = matcher.ratio()
            if ratio >= best_ratio:
                best, best_ratio = r, ratio
        if best is None:
            only_added.append(p)
        else:
            unpaired_removed.remove(best)
            pairs.append((p, best))

    diff = SectionDiff(
        key=new.key, new_title=new.title, prior_title=prior.title, figures_only_updates=figures_only
    )
    candidates: list[tuple[FilingChangeKind, str, str]] = (
        [("changed", p, r) for p, r in pairs]
        + [("added", p, "") for p in only_added]
        + [("removed", "", r) for r in unpaired_removed]
    )
    # Document order of the new filing, removed passages last (in the prior filing's order).
    order = {p: i for i, p in enumerate(new.paragraphs)}
    candidates.sort(key=lambda c: (c[1] == "", order.get(c[1], 0)))
    used = 0
    for kind, text_new, text_prior in candidates:
        passage = Passage(
            id=next_id + len(diff.passages),
            section=new.key,
            kind=kind,
            new=_clip(text_new),
            prior=_clip(text_prior),
        )
        size = len(passage.new) + len(passage.prior)
        if used + size > MAX_SECTION_CHARS:
            diff.truncated = True
            break
        used += size
        diff.passages.append(passage)
    return diff


ComparedSections = dict[FilingSectionKey, SectionDiff]


def compare_filings(new_document: str, prior_document: str) -> ComparedSections:
    """Diffs for every standard section found in both filings, in SECTION_KEYS order. Passage ids are unique across
    sections. A section found in only one filing is not compared (a parsing miss must never read as "all added")."""
    new_sections = split_sections(document_lines(new_document))
    prior_sections = split_sections(document_lines(prior_document))
    out: ComparedSections = {}
    next_id = 0
    for key in SECTION_KEYS:
        if key in new_sections and key in prior_sections:
            out[key] = diff_section(new_sections[key], prior_sections[key], next_id)
            next_id += len(out[key].passages)
    return out


def passage_index(compared: ComparedSections) -> dict[int, Passage]:
    return {p.id: p for d in compared.values() for p in d.passages}
