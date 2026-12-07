# COPS: content for the site and the chat

One copy of every piece of content that is both a page and chat grounding (ADR-0006). The Next.js build reads it to make pages; the ingest tool (M4.4) chunks and embeds it for retrieval.

| Folder | What | Files |
|---|---|---|
| `CASE/` | Case studies | `{id}_{lang}.md`, 15 ids |
| `LEAD/` | Leadership bios | `{id}_{lang}.md`, 3 ids |
| `ABOU/` | About, Our Story, timeline, practice areas | `about`, `our-story`, `timeline`, `practice-areas` |
| `PUBL/` | Subscriber-only publications (Phase 7) | empty for now |
| `AUDI/` | Audience pages: topic copy for one "Asking as" audience. **Chat only, never a site page or a card.** See `AUDI/README.md`. | `{audience}-{topic}_{lang}.md`, 24 ids |

- **Format:** `DOCS/STND/frontmatter_schema.md`. Check with `TOOL/.venv/bin/python3 TOOL/validate_frontmatter.py` (CI runs it).
- **Languages:** one file per language, sharing the `id`. English is the source. **Since 2026-12-07 (Lou, replacing D12) every translation is published (`active`) without native review**, in all seven languages, for CASE, LEAD, ABOU and AUDI. `translation` records the source (`machine`, `handoff`, or `reviewed` once a native speaker has checked it). Translated case-study, bio and About pages show one short AI-translation note (`content.aiTranslated`). A file set back to `draft` is neither shown nor retrieved, and its page falls back to English with the "English only" note.
- **Where it came from (2026-11-13):** `node TOOL/extract_handoff.mjs content` imported the English case studies from the scrape of asktmp.com (`DOCS/DSGN/webflow_export_2026-11/`), and the English bios plus all About, timeline and practice-area files (seven languages) from the design handoff. Case-study bodies and bios in ja, es, pt, fr, de and it are machine drafts (`translation: "machine"`); their titles come from the handoff's `CASE_L`.
- **Editing:** COPS is now the source of truth. Edit the Markdown directly. On a substantive change to English, bump `version` in every language of that id and update every translation in the same change (they stay `active`); if a translation cannot be updated at once, set it to `draft` so English shows instead. `TOOL/tests/test_translations_published.py` checks that every id is published in all seven languages, in lockstep. The importer never overwrites an existing file unless run with `--force`.
- **Images:** named in the frontmatter (`hero_image`, `portrait`) and stored as real files in `FRNT/public/images/`.
