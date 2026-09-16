"""Ingest the curated knowledge-base corpus (markdown with front matter) into kb_chunks.

Usage:
  python -m chat.kb.ingest --corpus-version 2026-09-16            # FTS only, or + embeddings if VOYAGE_API_KEY
  python -m chat.kb.ingest --corpus-version 2026-09-16 --dry-run  # parse and chunk, print a summary
  python -m chat.kb.ingest --corpus-dir path/to/notes --no-embed

Re-running a version replaces that version's rows. Chat searches the newest version unless
KB_CORPUS_VERSION pins one.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from chat.db import NewKbChunk

log = logging.getLogger(__name__)

DEFAULT_CORPUS_DIR = Path(__file__).parent / "corpus"
TARGET_TOKENS = 800
WORDS_PER_TOKEN = 0.75  # rough English average; good enough for chunk sizing
REQUIRED_FIELDS = ("title", "source")


@dataclass
class Document:
    path: Path
    title: str
    source: str
    url: str | None
    topic: str | None
    body: str


def parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Minimal `key: value` front matter between --- fences (no nesting needed for this corpus)."""
    text = text.lstrip("﻿")
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            key, value = line.split(":", 1)
            meta[key.strip().lower()] = value.strip().strip("\"'")
    return meta, match.group(2)


def load_documents(corpus_dir: Path) -> list[Document]:
    docs = []
    for path in sorted(corpus_dir.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        missing = [f for f in REQUIRED_FIELDS if not meta.get(f)]
        if missing:
            raise ValueError(f"{path.name}: missing front matter field(s) {', '.join(missing)}")
        docs.append(
            Document(
                path=path,
                title=meta["title"],
                source=meta["source"],
                url=meta.get("url") or None,
                topic=meta.get("topic") or None,
                body=body.strip(),
            )
        )
    return docs


def chunk_text(text: str, target_tokens: int = TARGET_TOKENS) -> list[str]:
    """Pack paragraphs into chunks of about target_tokens; split oversized paragraphs by words."""
    max_words = max(50, int(target_tokens * WORDS_PER_TOKEN))
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_words = 0
    for para in paragraphs:
        words = para.split()
        if len(words) > max_words:
            if current:
                chunks.append("\n\n".join(current))
                current, current_words = [], 0
            for start in range(0, len(words), max_words):
                chunks.append(" ".join(words[start : start + max_words]))
            continue
        if current_words + len(words) > max_words and current:
            chunks.append("\n\n".join(current))
            current, current_words = [], 0
        current.append(para)
        current_words += len(words)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def build_chunks(docs: list[Document]) -> list[NewKbChunk]:
    out = []
    for doc in docs:
        parts = chunk_text(doc.body)
        for i, part in enumerate(parts):
            title = doc.title if len(parts) == 1 else f"{doc.title} (part {i + 1})"
            out.append(NewKbChunk(source=doc.source, title=title, url=doc.url, topic=doc.topic, content=part))
    return out


def main(argv: list[str] | None = None) -> int:
    from chat.config import get_settings

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--corpus-dir", type=Path, default=DEFAULT_CORPUS_DIR)
    parser.add_argument("--corpus-version", required=True, help="e.g. 2026-09-16")
    parser.add_argument("--no-embed", action="store_true", help="skip embeddings even if VOYAGE_API_KEY is set")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    settings = get_settings()
    chunks = build_chunks(load_documents(args.corpus_dir))
    log.info("parsed %d chunks from %s", len(chunks), args.corpus_dir)

    if not args.no_embed and settings.voyage_api_key:
        from chat.embeddings import VoyageEmbedder

        vectors = VoyageEmbedder(settings.voyage_api_key, settings.voyage_model).embed(
            [f"{c.title}\n\n{c.content}" for c in chunks], "document"
        )
        for chunk, vector in zip(chunks, vectors, strict=True):
            chunk.embedding = vector
        log.info("embedded %d chunks with %s", len(chunks), settings.voyage_model)
    else:
        log.info("embeddings skipped; chat will use full-text search only")

    if args.dry_run:
        for c in chunks:
            log.info("  [%s] %s (%d words)", c.topic, c.title, len(c.content.split()))
        return 0

    from chat.db import PostgresStorage

    storage = PostgresStorage(settings.database_url, min_size=1, max_size=1)
    try:
        written = storage.kb_replace_corpus(args.corpus_version, chunks)
    finally:
        storage.close()
    log.info("wrote %d chunks for corpus_version=%s", written, args.corpus_version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
