# Retrieval with the paywall enforced before anything reaches the prompt.
#
# ADR-0007 (spec 3b): for a non-subscriber, retrieval never passes the
# text of `access_tier: subscriber` content to the model. It passes only
# the titles and one-line summaries of matching gated documents, marked
# subscriber-only: exactly enough for a teaser.
#
# Three layers hold that line for the Postgres retriever:
#   1. The search asks for the public tier only.
#   2. The transaction runs as the visitor's app role, so row level
#      security on corpus_chunks refuses subscriber rows even if the
#      tier list were wrong (Phase 4 decision 1).
#   3. Every returned passage is checked again here; a non-public one
#      for a non-subscriber is dropped and logged as an error.
# Teasers come from the corpus_teasers view, which has no text column.
#
# Languages: the visitor's language is searched first, then English,
# so a document missing or unpublished in the visitor's language is
# still found; when both match, the visitor's language wins. Since
# 2026-12-07 every case study, bio, About file and audience page is
# published in all seven languages. The model writes in the visitor's
# language whatever the source language.
#
# Audience pages (COPS/AUDI, doc_type audience_page) are TMP's topic copy
# written for one "Asking as" audience; the audience sits in the chunk
# metadata. When the visitor picked an audience, other audiences' pages
# are excluded (in SQL, before the candidate limit, so they never take a
# slot) and the visitor's own pages get a small score boost. With no
# audience, or "just curious", audience pages are searched like any
# document, but only the best-scoring page per topic is kept: the five
# versions of a topic share most of their facts, and without that rule
# they would crowd case studies out of the six passages. Excluding them
# instead would lose facts that only these pages hold (CSPARC, the RUSI
# work, the battery-subsidy advice). In both cases at most
# AUDIENCE_PAGE_LIMIT pages are kept per search (cap_pages applies the
# cap again after the two languages are merged), so case studies (the
# only documents that can become cards) keep their places. The audience
# rules only remove or reorder passages; they never widen the access
# tiers.
#
# MemoryRetriever implements the same rules over the COPS/ files, for
# local work without a database and for unit tests.
#
# Author: Lou Munden
# Copyright 2026 合同会社 TMP Climate and Lou Munden

"""Hybrid retrieval with access-tier filtering and teasers."""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Optional, Protocol, Sequence

from .catalog import read_frontmatter
from .db import Database, as_app_role
from .embedding import QueryEmbedder, normalise_text, vector_literal
from .identity import Identity

log = logging.getLogger("tmpbot.retrieval")

MAX_PASSAGES = 6
MAX_TEASERS = 3
# Passages of the MAX_PASSAGES budget kept for earlier turns' material
# (merge_bundles).
CARRY_SLOTS = 3
CANDIDATES_PER_LANGUAGE = 8
# Every fused row of match_corpus_chunks (two arms of its default
# candidate_count of 40), so the audience filter sees them all.
FUSED_ROWS = 80

PUBLIC = "public"
SUBSCRIBER = "subscriber"

# "Asking as" keys that have audience pages: prompt.AUDIENCES without
# "just_curious" (prompt imports this module, so the list is repeated
# here; a test keeps the two equal, and the frontmatter validator uses
# the same values).
AUDIENCE_PAGE_KEYS = ("investor", "corporate", "government", "funder",
                      "non_profit")
# Score multiplier for the visitor's own audience pages. Fused scores
# differ by about 1/(60+rank)^2 per rank, so 1.1 lifts a page several
# ranks: enough to win a place among the six, not to bury the case
# studies.
AUDIENCE_BOOST = 1.1
# Most audience pages (documents, with all their chunks) one search
# keeps. Their copy is broad, so without a cap they fill the passages
# that case studies need.
AUDIENCE_PAGE_LIMIT = 2


@dataclass(frozen=True)
class Passage:
    """A chunk of content the model may read.

    Attributes:
        doc_id: Document id (a case-study id for case studies).
        doc_type: ``case_study``, ``publication``, ``about`` and so on.
        language: Language of the text.
        title: Document title.
        text: The chunk text.
        access_tier: ``public`` or ``subscriber``.
        score: Fused relevance score, higher is better.
        year: Year from the frontmatter, when known.
        audience: For an audience page, the audience it was written
            for; None for every other document.
        topic: For an audience page, its topic id.
    """

    doc_id: str
    doc_type: str
    language: str
    title: str
    text: str
    access_tier: str
    score: float = 0.0
    year: Optional[int] = None
    audience: Optional[str] = None
    topic: Optional[str] = None


@dataclass(frozen=True)
class Teaser:
    """Title and summary of a gated document, for a non-subscriber.

    Attributes:
        doc_id: Document id.
        doc_type: Document type.
        language: Language of the title and summary.
        title: Title.
        summary: One-line summary.
    """

    doc_id: str
    doc_type: str
    language: str
    title: str
    summary: str


@dataclass(frozen=True)
class RetrievalBundle:
    """What retrieval hands the prompt builder.

    Attributes:
        passages: Readable chunks, best first.
        teasers: Gated documents the visitor may only hear about.
    """

    passages: tuple[Passage, ...] = ()
    teasers: tuple[Teaser, ...] = field(default_factory=tuple)


class Retriever(Protocol):
    """Finds reference material for a question."""

    async def retrieve(self, query: str, language: str,
                       identity: Identity,
                       audience: Optional[str] = None) -> RetrievalBundle:
        """Retrieve material for one question.

        Args:
            query: Search text.
            language: The visitor's locale.
            identity: The caller; decides the tiers.
            audience: The "Asking as" key, or None.

        Returns:
            RetrievalBundle: Passages and teasers.
        """
        ...


def search_languages(language: str) -> list[str]:
    """Languages to search, the visitor's first.

    Args:
        language: The visitor's locale.

    Returns:
        list[str]: ``[language]``, plus ``en`` when different.
    """
    return [language] if language == "en" else [language, "en"]


def allowed_tiers(identity: Identity) -> list[str]:
    """Access tiers the caller may read.

    Args:
        identity: The caller.

    Returns:
        list[str]: Both tiers for subscribers, else public only.
    """
    return [PUBLIC, SUBSCRIBER] if identity.subscriber else [PUBLIC]


def enforce_tiers(passages: Sequence[Passage],
                  identity: Identity) -> list[Passage]:
    """Drop any passage the caller may not read (the last check).

    Args:
        passages: Candidate passages.
        identity: The caller.

    Returns:
        list[Passage]: Passages in an allowed tier.
    """
    tiers = set(allowed_tiers(identity))
    kept = []
    for p in passages:
        if p.access_tier in tiers:
            kept.append(p)
        else:
            log.error("gated passage reached the backend filter; dropped",
                      extra={"doc_id": p.doc_id, "plan": identity.plan})
    return kept


def page_audience(audience: Optional[str]) -> Optional[str]:
    """The audience whose pages a visitor should see, if any.

    Args:
        audience: The "Asking as" key, or None.

    Returns:
        Optional[str]: The key when it has audience pages; None for no
        audience, "just_curious" or an unknown value.
    """
    return audience if audience in AUDIENCE_PAGE_KEYS else None


def apply_audience(passages: Sequence[Passage],
                   audience: Optional[str]) -> list[Passage]:
    """Apply the audience rules to candidate passages.

    With an audience: drop other audiences' pages and boost the
    visitor's own. Without one: keep only the best-scoring page per
    topic. Either way, keep at most ``AUDIENCE_PAGE_LIMIT`` pages, the
    best ones, each with all of its chunks. Other documents pass through
    unchanged. Nothing here adds a passage, so the tier filtering done
    before and after still holds.

    Args:
        passages: Candidates (any order).
        audience: The "Asking as" key, or None.

    Returns:
        list[Passage]: The kept passages, best first.
    """
    key = page_audience(audience)
    candidates: list[Passage] = []
    for p in passages:
        if p.audience is None or key is None:
            candidates.append(p)
        elif p.audience == key:
            candidates.append(replace(p, score=p.score * AUDIENCE_BOOST))
    candidates.sort(key=lambda p: (-p.score, p.doc_id))
    winners: list[str] = []
    topics: set[str] = set()
    for p in candidates:
        if p.audience is None or p.doc_id in winners:
            continue
        topic = p.topic or p.doc_id
        if len(winners) < AUDIENCE_PAGE_LIMIT and topic not in topics:
            winners.append(p.doc_id)
            topics.add(topic)
    return [p for p in candidates
            if p.audience is None or p.doc_id in winners]


def cap_pages(passages: Sequence[Passage]) -> list[Passage]:
    """Keep at most ``AUDIENCE_PAGE_LIMIT`` audience pages, one per topic.

    ``apply_audience`` caps the pages of one search, but the database
    retriever searches the visitor's language and English separately.
    Since audience pages exist in every language (2026-12-07), the two
    searches can pick different pages, so the cap is applied again to
    the merged list. Scores are not changed; the best pages win.

    Args:
        passages: Merged passages, best first.

    Returns:
        list[Passage]: The same passages minus the surplus pages, in
        the same order.
    """
    winners: list[str] = []
    topics: set[str] = set()
    for p in passages:
        if p.audience is None or p.doc_id in winners:
            continue
        topic = p.topic or p.doc_id
        if len(winners) < AUDIENCE_PAGE_LIMIT and topic not in topics:
            winners.append(p.doc_id)
            topics.add(topic)
    return [p for p in passages
            if p.audience is None or p.doc_id in winners]


def _metadata_text(metadata: Any, key: str) -> Optional[str]:
    """Read a string field from chunk metadata.

    Args:
        metadata: The JSONB metadata.
        key: Field name.

    Returns:
        Optional[str]: The value when it is a non-empty string.
    """
    if isinstance(metadata, dict):
        value = metadata.get(key)
        if isinstance(value, str) and value:
            return value
    return None


def merge_passages(passages: Sequence[Passage], language: str,
                   limit: int = MAX_PASSAGES) -> list[Passage]:
    """Order passages by score, one language per document.

    When a document matched in both the visitor's language and English,
    the visitor's language wins.

    Args:
        passages: Candidates from every searched language.
        language: The visitor's locale.
        limit: Most passages to keep.

    Returns:
        list[Passage]: Best first.
    """
    doc_lang: dict[str, str] = {}
    for p in passages:
        if p.language == language or p.doc_id not in doc_lang:
            doc_lang[p.doc_id] = p.language
    kept = [p for p in passages if doc_lang[p.doc_id] == p.language]
    kept.sort(key=lambda p: (-p.score, p.doc_id))
    return kept[:limit]


def merge_bundles(primary: RetrievalBundle,
                  carried: Sequence[RetrievalBundle],
                  limit: int = MAX_PASSAGES,
                  carry_slots: int = CARRY_SLOTS) -> RetrievalBundle:
    """Merge the current question's material with earlier turns' material.

    The reference block is rebuilt on every turn, so the writer sees its
    earlier answers but not their sources. Keeping some of those sources
    in the block stops it from doubting itself. The merge keeps the
    total inside ``limit``:

    * the current question's passages come first, in their own order;
    * up to ``carry_slots`` passages from earlier turns follow, taken
      round-robin (the most recent turn first), one per document;
    * if earlier turns have fewer to give, the current question uses the
      spare room, and the other way round.

    Scores from different queries are not comparable, so nothing is
    re-sorted. Teasers merge the same way, within ``MAX_TEASERS``.

    Args:
        primary: Material for the current question.
        carried: Material for earlier questions, most recent first.
        limit: Most passages in the result.
        carry_slots: Passages reserved for earlier turns.

    Returns:
        RetrievalBundle: Merged, deduplicated material.
    """
    own: list[Passage] = []
    seen: set[str] = set()
    for p in primary.passages:
        if p.doc_id not in seen:
            seen.add(p.doc_id)
            own.append(p)
    queues = [list(b.passages) for b in carried]
    extra: list[Passage] = []
    while any(queues):
        for queue in queues:
            while queue:
                p = queue.pop(0)
                if p.doc_id not in seen:
                    seen.add(p.doc_id)
                    extra.append(p)
                    break
    take_carry = min(len(extra), carry_slots)
    take_own = min(len(own), max(limit - take_carry, 0))
    take_carry = min(len(extra), max(limit - take_own, 0))
    passages = own[:take_own] + extra[:take_carry]

    teasers: list[Teaser] = []
    seen_teasers: set[str] = set()
    for t in [*primary.teasers, *(t for b in carried for t in b.teasers)]:
        if t.doc_id not in seen_teasers:
            seen_teasers.add(t.doc_id)
            teasers.append(t)
    return RetrievalBundle(tuple(passages), tuple(teasers[:MAX_TEASERS]))


def _year(metadata: Any) -> Optional[int]:
    """Read a year from chunk metadata.

    Args:
        metadata: The JSONB metadata.

    Returns:
        Optional[int]: The year, if a sensible one is present.
    """
    if isinstance(metadata, dict):
        value = metadata.get("year")
        if isinstance(value, int) and 1900 <= value <= 2100:
            return value
    return None


# ----------------------------------------------------------------------
# Postgres
# ----------------------------------------------------------------------

# The audience filter wraps match_corpus_chunks instead of changing it:
# the function returns every fused row (FUSED_ROWS) with its metadata,
# other audiences' pages are dropped here, before any limit, and the
# best `per_kind` rows of each kind come back: audience pages and other
# documents are ranked apart, so pages can never use up the other
# documents' candidate places. With no audience (NULL) no page is
# dropped. The tier list and row level security still apply inside the
# function, which is unchanged.
SEARCH_SQL = """
SELECT doc_id, doc_type, language, title, chunk_text, access_tier,
       score, metadata
  FROM (
      SELECT m.*,
             row_number() OVER (
                 PARTITION BY (m.metadata->>'audience') IS NULL
                 ORDER BY m.score DESC, m.chunk_id
             ) AS kind_rank
        FROM public.match_corpus_chunks(
                 %(vector)s::vector, %(query)s, %(language)s, %(tiers)s,
                 %(fused)s, match_embedding_model => %(model)s) m
       WHERE %(audience)s::text IS NULL
          OR m.metadata->>'audience' IS NULL
          OR m.metadata->>'audience' = %(audience)s::text
  ) ranked
 WHERE kind_rank <= %(per_kind)s
 ORDER BY score DESC, chunk_id
"""

# Gated documents whose title, summary or topics share a word with the
# question. The OR-ed query mirrors match_corpus_chunks' lexical arm.
TEASER_SQL = """
WITH q AS (
    SELECT nullif(replace(plainto_tsquery('public.simple_unaccent', %s)
                          ::TEXT, ' & ', ' | '), '')::tsquery AS query
)
SELECT t.doc_id, t.doc_type, t.language, t.title, t.summary,
       ts_rank_cd(
           to_tsvector('public.simple_unaccent',
                       t.title || ' ' || coalesce(t.summary, '') || ' '
                       || array_to_string(t.topics, ' ')),
           q.query) AS rank
  FROM public.corpus_teasers t, q
 WHERE q.query IS NOT NULL
   AND t.language = ANY(%s)
   AND to_tsvector('public.simple_unaccent',
                   t.title || ' ' || coalesce(t.summary, '') || ' '
                   || array_to_string(t.topics, ' ')) @@ q.query
 ORDER BY rank DESC, t.doc_id
 LIMIT %s
"""


class PgRetriever:
    """Hybrid search over corpus_chunks, run as the visitor's role.

    Args:
        db: Database helper.
        embedder: Query embedder; its model must match the index.
    """

    def __init__(self, db: Database, embedder: QueryEmbedder) -> None:
        """Create the retriever.

        Args:
            db: Database helper.
            embedder: Query embedder.
        """
        self.db = db
        self.embedder = embedder

    async def retrieve(self, query: str, language: str,
                       identity: Identity,
                       audience: Optional[str] = None) -> RetrievalBundle:
        """Retrieve passages and, for non-subscribers, teasers.

        Args:
            query: Search text.
            language: The visitor's locale.
            identity: The caller.
            audience: The "Asking as" key, or None.

        Returns:
            RetrievalBundle: The material.
        """
        vector = await self.embedder.embed_query(query)
        literal = vector_literal(vector)
        return await asyncio.to_thread(
            self._search, literal, query, language, identity, audience
        )

    def _search(self, literal: str, query: str, language: str,
                identity: Identity,
                audience: Optional[str] = None) -> RetrievalBundle:
        """Run the searches in one read-only transaction.

        Args:
            literal: pgvector literal of the query embedding.
            query: Search text.
            language: The visitor's locale.
            identity: The caller.
            audience: The "Asking as" key, or None.

        Returns:
            RetrievalBundle: The material.
        """
        langs = search_languages(language)
        tiers = allowed_tiers(identity)
        key = page_audience(audience)
        found: list[Passage] = []
        teasers: list[Teaser] = []
        with self.db.connect() as conn:
            as_app_role(conn, identity)
            for lang in langs:
                rows = conn.execute(SEARCH_SQL, {
                    "vector": literal, "query": query, "language": lang,
                    "tiers": tiers, "fused": FUSED_ROWS,
                    "model": self.embedder.model, "audience": key,
                    "per_kind": CANDIDATES_PER_LANGUAGE,
                }).fetchall()
                candidates = apply_audience([
                    Passage(doc_id=r[0], doc_type=r[1], language=r[2],
                            title=r[3], text=r[4], access_tier=r[5],
                            score=float(r[6]), year=_year(r[7]),
                            audience=_metadata_text(r[7], "audience"),
                            topic=_metadata_text(r[7], "topic"))
                    for r in rows
                ], key)
                found.extend(candidates[:CANDIDATES_PER_LANGUAGE])
            if not identity.subscriber:
                rows = conn.execute(
                    TEASER_SQL, (query, langs, MAX_TEASERS * 2)
                ).fetchall()
                teasers = _dedupe_teasers(
                    [Teaser(r[0], r[1], r[2], r[3], r[4] or "")
                     for r in rows], language)
            conn.rollback()  # read only; also ends SET LOCAL ROLE
        merged = merge_passages(enforce_tiers(found, identity), language,
                                limit=len(found))
        passages = cap_pages(merged)[:MAX_PASSAGES]
        return RetrievalBundle(tuple(passages), tuple(teasers))


def _dedupe_teasers(teasers: Sequence[Teaser],
                    language: str) -> list[Teaser]:
    """One teaser per document, the visitor's language first.

    Args:
        teasers: Candidates, best first.
        language: The visitor's locale.

    Returns:
        list[Teaser]: At most ``MAX_TEASERS``.
    """
    best: dict[str, Teaser] = {}
    order: list[str] = []
    for t in teasers:
        if t.doc_id not in best:
            best[t.doc_id] = t
            order.append(t.doc_id)
        elif t.language == language:
            best[t.doc_id] = t
    return [best[d] for d in order][:MAX_TEASERS]


# ----------------------------------------------------------------------
# In memory (local work, unit tests)
# ----------------------------------------------------------------------

_WORD_RE = re.compile(r"\w+", re.UNICODE)
_SECTIONS = ("CASE", "ABOU", "LEAD", "PUBL", "AUDI")
_TYPE_MAP = {"practice-areas": "practice_areas"}


@dataclass(frozen=True)
class _Doc:
    """A COPS document held in memory."""

    doc_id: str
    doc_type: str
    language: str
    title: str
    summary: str
    text: str
    access_tier: str
    year: Optional[int]
    words: frozenset[str]
    audience: Optional[str] = None
    topic: Optional[str] = None


def _words(text: str) -> frozenset[str]:
    """Distinct words of two or more characters, accent-insensitive.

    Args:
        text: Any text.

    Returns:
        frozenset[str]: The words.
    """
    return frozenset(w for w in _WORD_RE.findall(normalise_text(text))
                     if len(w) >= 2)


def _body(path: Path) -> str:
    """Return a Markdown file's body without the frontmatter.

    Args:
        path: The file.

    Returns:
        str: The body.
    """
    text = path.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4:].strip()
    return text.strip()


class MemoryRetriever:
    """Word-overlap retrieval over the active COPS/ files.

    Same tier rules as the Postgres retriever: non-subscribers get
    public passages plus subscriber titles and summaries only.

    Args:
        docs: Documents to search; see ``from_cops``.
    """

    def __init__(self, docs: Sequence[_Doc]) -> None:
        """Create the retriever.

        Args:
            docs: Documents.
        """
        self.docs = list(docs)

    @classmethod
    def from_cops(cls, cops_dir: Path) -> "MemoryRetriever":
        """Load every active document under ``COPS/``.

        Args:
            cops_dir: The ``COPS/`` folder.

        Returns:
            MemoryRetriever: The retriever.
        """
        docs = []
        for section in _SECTIONS:
            for path in sorted((cops_dir / section).glob("*.md")):
                meta = read_frontmatter(path)
                if meta.get("source_lifecycle") != "active":
                    continue
                doc_type = str(meta.get("type", ""))
                doc_type = _TYPE_MAP.get(doc_type, doc_type)
                title = str(meta.get("title") or meta.get("name") or "")
                body = _body(path)
                summary = str(meta.get("summary") or "")
                year = meta.get("year")
                audience = meta.get("audience")
                topic = meta.get("topic")
                docs.append(_Doc(
                    doc_id=str(meta.get("id")),
                    doc_type=doc_type,
                    language=str(meta.get("language")),
                    title=title,
                    summary=summary,
                    text=body,
                    access_tier=str(meta.get("access_tier", PUBLIC)),
                    year=year if isinstance(year, int) else None,
                    words=_words(f"{title} {summary} {body}"),
                    audience=audience if isinstance(audience, str)
                    else None,
                    topic=topic if isinstance(topic, str) else None,
                ))
        return cls(docs)

    async def retrieve(self, query: str, language: str,
                       identity: Identity,
                       audience: Optional[str] = None) -> RetrievalBundle:
        """Retrieve by shared words.

        Args:
            query: Search text.
            language: The visitor's locale.
            identity: The caller.
            audience: The "Asking as" key, or None.

        Returns:
            RetrievalBundle: The material.
        """
        q = _words(query)
        langs = set(search_languages(language))
        tiers = set(allowed_tiers(identity))
        key = page_audience(audience)
        scored = []
        teasers = []
        for d in self.docs:
            if d.language not in langs:
                continue
            if key is not None and d.audience not in (None, key):
                continue
            overlap = len(q & d.words)
            if not overlap:
                continue
            score = overlap / (1 + len(q))
            if d.access_tier in tiers:
                scored.append(Passage(d.doc_id, d.doc_type, d.language,
                                      d.title, d.text, d.access_tier,
                                      score, d.year, d.audience, d.topic))
            elif d.access_tier == SUBSCRIBER:
                head = _words(d.title + " " + d.summary)
                if q & head:
                    teasers.append((score, Teaser(
                        d.doc_id, d.doc_type, d.language, d.title,
                        d.summary)))
        teasers.sort(key=lambda st: (-st[0], st[1].doc_id))
        passages = merge_passages(
            enforce_tiers(apply_audience(scored, key), identity), language)
        return RetrievalBundle(
            tuple(passages),
            tuple(_dedupe_teasers([t for _, t in teasers], language)),
        )
