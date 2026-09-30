"""Helpers shared by the ticker analyst and macro agents: source hygiene and prompt serialization."""

from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlparse

from research.models import Source

# docs/CONTRACTS.md#degraded-digests: `ticker_digests.model` is `<shape tag>:<cause>` for degraded digests.
# Consumers match on these prefixes and never parse headlines.
LIMITED_MODEL_TAG = "fallback:limited"
UNAVAILABLE_MODEL_TAG = "fallback:unavailable"
DEGRADED_PREFIXES = (LIMITED_MODEL_TAG, UNAVAILABLE_MODEL_TAG)


def degraded_tag(shape_tag: str, cause: str) -> str:
    return f"{shape_tag}:{cause}"


def is_degraded(model: str | None) -> bool:
    return model is not None and model.startswith(DEGRADED_PREFIXES)


def is_limited(model: str | None) -> bool:
    return model is not None and model.startswith(LIMITED_MODEL_TAG)


def is_unavailable(model: str | None) -> bool:
    return model is not None and model.startswith(UNAVAILABLE_MODEL_TAG)


def domain_allowed(url: str, domains: Iterable[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def dumps(data: Any) -> str:
    """Deterministic JSON for prompts (sorted keys keep cache prefixes and diffs stable)."""
    return json.dumps(data, sort_keys=True, ensure_ascii=False, indent=1)


def clean_sources(
    sources: list[Source],
    *,
    known_urls: set[str],
    allowed_domains: Iterable[str],
) -> tuple[list[Source], dict[int, int]]:
    """Keep sources with a URL we actually saw or from an allowlisted domain; re-number ids from 0.

    Returns the cleaned list and a mapping old_id -> new_id.
    """
    domains = tuple(allowed_domains)
    kept: list[Source] = []
    remap: dict[int, int] = {}
    seen_urls: dict[str, int] = {}
    for src in sources:
        url = src.url.strip()
        if not url.startswith(("http://", "https://")):
            continue
        if url not in known_urls and not domain_allowed(url, domains):
            continue
        if url in seen_urls:
            remap[src.id] = seen_urls[url]
            continue
        new_id = len(kept)
        remap[src.id] = new_id
        seen_urls[url] = new_id
        kept.append(Source(id=new_id, title=src.title, url=url, publisher=src.publisher))
    return kept, remap


def remap_ids(ids: list[int], remap: dict[int, int]) -> list[int]:
    return list(dict.fromkeys(remap[i] for i in ids if i in remap))
