# Audience pages in the visitor's language (2026-12-07).
#
# Every audience page now exists in all seven languages. Retrieval must
# pick the visitor's language for them exactly as it does for case
# studies, and the two-page cap must hold after the visitor's-language
# and English searches are merged (the database retriever runs them
# separately, so each could pick different pages).
#
# Author: Lou Munden
# Copyright 2026 合同会社 TMP Climate and Lou Munden

"""Language choice and the page cap for translated audience pages."""

from __future__ import annotations

import asyncio

import pytest

from tmpbot_backend.config import REPO_ROOT
from tmpbot_backend.identity import ANONYMOUS
from tmpbot_backend.retrieval import (
    AUDIENCE_PAGE_LIMIT,
    MemoryRetriever,
    Passage,
    cap_pages,
    merge_passages,
)

MEMORY = MemoryRetriever.from_cops(REPO_ROOT / "COPS")
DEBT = "What does TMP do on sovereign debt?"
# The sovereign-debt question as a visitor would ask it. The in-memory
# retriever matches words, so the question is in the visitor's language
# (the real retriever also matches meaning across languages).
DEBT_ASKED = {
    "ja": "ソブリン債務",
    "es": "¿Qué hace TMP en deuda soberana?",
    "pt": "O que a TMP faz em dívida soberana?",
    "fr": "Que fait TMP sur la dette souveraine ?",
    "de": "Staatsverschuldung und Staatsschuldenkrise",
    "it": "Cosa fa TMP sul debito sovrano?",
}
LANGS = list(DEBT_ASKED)


def _passage(doc_id, score, language, audience=None, topic=None):
    """A small passage for the unit tests.

    Args:
        doc_id: Document id.
        score: Score.
        language: Language of the passage.
        audience: Audience key for an audience page.
        topic: Topic id for an audience page.

    Returns:
        Passage: The passage.
    """
    return Passage(doc_id, "audience_page" if audience else "case_study",
                   language, doc_id, f"{doc_id} {language}", "public",
                   score, None, audience, topic)


@pytest.mark.parametrize("language", LANGS)
def test_audience_page_comes_in_the_visitors_language(language):
    """An investor asking in another language reads the investor debt
    page in that language, not the English one."""
    bundle = asyncio.run(MEMORY.retrieve(DEBT_ASKED[language], language,
                                         ANONYMOUS, audience="investor"))
    pages = [p for p in bundle.passages
             if p.doc_id == "investor-sovereign-debt"]
    assert pages, "the investor debt page is retrieved"
    assert {p.language for p in pages} == {language}


def test_english_visitor_still_reads_english_pages():
    """English visitors are unchanged."""
    bundle = asyncio.run(MEMORY.retrieve(DEBT, "en", ANONYMOUS,
                                         audience="investor"))
    assert {p.language for p in bundle.passages} == {"en"}


def test_cap_holds_after_merging_two_languages():
    """The ja search kept pages A and B, the en search C and D; after
    the merge only the best two pages remain, with all their chunks."""
    passages = merge_passages([
        _passage("case-a", 0.040, "ja"),
        _passage("funder-a", 0.050, "ja", "funder", "a"),
        _passage("funder-b", 0.030, "ja", "funder", "b"),
        _passage("funder-c", 0.045, "en", "funder", "c"),
        _passage("funder-d", 0.035, "en", "funder", "d"),
    ], "ja", limit=10)
    kept = cap_pages(passages)
    pages = [p.doc_id for p in kept if p.audience]
    assert AUDIENCE_PAGE_LIMIT == 2
    assert pages == ["funder-a", "funder-c"]
    assert [p.doc_id for p in kept] == ["funder-a", "funder-c", "case-a"]


def test_cap_keeps_one_page_per_topic_and_plain_documents():
    """Two pages on one topic: the better one stays; case studies are
    never removed."""
    kept = cap_pages([
        _passage("funder-debt", 0.05, "ja", "funder", "debt"),
        _passage("investor-debt", 0.04, "en", "investor", "debt"),
        _passage("case-a", 0.03, "ja"),
        _passage("case-b", 0.02, "en"),
    ])
    assert [p.doc_id for p in kept] == ["funder-debt", "case-a", "case-b"]
