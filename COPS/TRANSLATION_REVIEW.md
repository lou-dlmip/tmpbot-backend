# Translation review notes (M3.5)

**Status (2026-12-07): every translation is published.** Lou decided on 2026-12-07 to publish all site content in ja, es, pt, fr, de and it **without native-speaker review**, replacing D12 ("drafts stay hidden until a native speaker signs them off"). Every non-English file in `COPS/CASE`, `COPS/LEAD`, `COPS/ABOU` and `COPS/AUDI` is `source_lifecycle: "active"`: shown on the site and retrieved by the chat. Translated case-study, bio and About pages carry one short AI-translation note (`content.aiTranslated`), because readers of AI-translated content must be able to see that AI was involved. The UI strings in `FRNT/messages/` were always served in every language.

Before publishing, each file was compared with its current English original line by line and corrected (2026-12-07); the 24 audience pages were translated into the six languages the same day. Native review stays welcome: a reviewer corrects a file and sets `translation: "reviewed"`. The notes below say what to check first.

## What needs review

| Source | Files | `translation` |
|---|---|---|
| Design handoff copy | `COPS/ABOU/about_*`, `our-story_*`, `timeline_*`; all of `FRNT/messages/{ja,es,pt,fr,de,it}.json`; case-study titles | `handoff` |
| Machine translations (2026-11-13, checked again 2026-12-07) | `COPS/CASE/*_{ja,es,pt,fr,de,it}.md` (bodies, dates, translated partner descriptions), `COPS/LEAD/*_{…}.md`, `COPS/ABOU/practice-areas_*` (title only), and the supplement strings in `TOOL/data/ui_supplement.json` ("English only" note, fair-use note, AI-translation note) | `machine` |
| Machine translations (2026-12-07) | `COPS/AUDI/*_{ja,es,pt,fr,de,it}.md` (all 24 audience pages; chat grounding only) | `machine` |

## How to sign a file off

1. Read the file next to its `_en.md` original and correct the text in place.
2. Set `translation: "reviewed"` (the file is already `active`).
3. Run `TOOL/.venv/bin/python3 TOOL/validate_frontmatter.py`. It must report 0 errors.

UI strings in `FRNT/messages/` are generated, so fix them in the handoff's place of record instead: either a new handoff export, or `TOOL/data/ui_supplement.json` for the supplement strings. Then run `npm run extract:strings` in `FRNT/`.

## Points the drafts flagged for reviewers

**All languages**
- Partner and funder **organisation names stay in English**, including notes in brackets such as "MSCI (financial services company based in New York, USA)" and "ODI (UK Think Tank)". Only the Landesa entry (a full sentence) is translated. Decide whether the bracketed notes should be translated.
- **Numbers use local formats.** For example, 85,260 is written 85.260 in de, es and it and 85 260 in fr; 5.5 is written 5,5. Japanese uses 万 and 億: $5m becomes 500万ドル.
- In the Angel case study, "Transition Minerals" (the project) follows each language's handoff title.
- Fixed 2026-11-15 (Lou approved): "Brumadhino" is now Brumadinho in every language, and the English "more 300 processing assets" now reads "more than 300". Both were copied from the live site. `transition-minerals` is at version 1.1.
- Fixed 2026-11-15 (Lou approved): the two Dryad "Lessons learned" items are now `###` sub-headings, each followed by its sentence, in every language. `dryad` is at version 1.1. Reviewers: check the sub-heading wording.
- Willie Munden's bio, "biometric data": this probably means forest or field measurements, not data about people. Check the wording in every language.

**ja**
- Job titles: マネージングディレクター (Yumiko), チーフエンジニア, 創業者. Japanese companies are written in Japanese (住友グループ, 三菱グループ, 天理大学), and people's names stay in Latin script. Check the official name of Yumiko's degree course at Tenri University (ポルトガル語・ブラジル研究).
- Terms: IPLCs → 先住民族や地域コミュニティ, fortress conservation → 要塞型保全, tailings ponds → 鉱滓ダム.

**de**
- Titles: Geschäftsführerin, Chefingenieur, Gründer. "Côte d'Ivoire" uses a plain apostrophe. The degree is rendered „Luso-Brasilianistik“.

**es / pt**
- IPLC and EWE are kept as English abbreviations. The UN may use local forms (for example PICL); confirm which to use.
- es: "costo" (not "coste"), "búsqueda de rentas", "autorreporte", "herramienta de manejo de plagas y enfermedades".
- pt (Brazilian): "due diligence" and "advocacy" stay as English loanwords; "busca de renda", "autorrelato", RSPO mills → "usinas de processamento".
- Titles: Directora general / Diretora-geral, Ingeniero jefe / Engenheiro-chefe, Fundador.

**fr / it**
- fr uses PACL for IPLC, and « conservation forteresse ». "Due diligence" is kept in both languages; fr could use « vérification diligente » instead.
- The fr body follows the handoff title "Mission Climat"; it keeps "Mission Climate Project".
- Titles: fr Directrice générale; it Amministratrice delegata, Ingegnere capo. "Based in" became it "ha base in".

## Check first: points from the 2026-12-07 pass

**All languages**
- "A climate philanthropy" (El Niño funder, unnamed on purpose) is rendered as a philanthropic organisation, not a foundation: ja 気候分野の慈善団体, es «organización filantrópica dedicada al clima», pt "organização filantrópica voltada ao clima", fr « organisation philanthropique dédiée au climat », de „philanthropische Klimaorganisation“, it "organizzazione filantropica per il clima". The earlier drafts said "foundation", which is narrower than the English.
- "Super El Niño" is kept as a term in every language (the drafts had "extreme").
- Willie Munden's "biometric data" now reads as forest measurement: ja 生物計測（バイオメトリック）データ, es «datos de biometría forestal», pt "dados de biometria florestal", fr « données de biométrie forestière », de „forstbiometrische Messdaten“, it "dati di biometria forestale".
- "Social license (to operate)": ja 社会的操業許可, fr « licence sociale d’exploitation », de „soziale Betriebserlaubnis“, it "licenza sociale a operare". The Social License Platform keeps its translated case-study title.
- "UK Ministry of Defence" stays in English under the organisation-name rule; in fr and de it reads oddly in running text.
- Audience labels in audience-page titles: ja 助成財団向け / 投資家向け / 企業向け / 政府向け / 非営利団体向け; es, pt, fr, de, it per file (pt "Organizações sem fins lucrativos" and de „Gemeinnützige Organisationen“ are long).
- "Grupo Sumitomo" / "Grupo Mitsubishi" in es, pt and it bios (organisation names would otherwise stay in English).

**ja**
- 当社 voice throughout (TMP speaking as "we"), per `BOTS/PRMT/voice.md`. About subtitle 当社も同じです。; Our Story title 当社の歩み.
- Case-study date fields are plain ranges (2023–2026, 2026–現在) without 年.
- transition-minerals: "our efforts to fight climate change" (everyone's, not TMP's) → 気候変動と闘う取り組みそのもの.
- Audience pages: 短期的な気候変動 for "near-term climate change"; 440億〜1,910億米ドル for US$44–191bn.

**es / pt**
- es: "diligencia debida" in three case studies (the loanword rule applies to pt, fr, it); "actualidad" for "present" in dates.
- pt: "advocacy" kept, including "a quem faz advocacy"; "abocanhar uma parte" for "takes a bite out of".

**fr / it**
- fr: EMAPE for ASM; « Bailleurs de fonds » for funders; « Plateforme de licence sociale ».
- fr practice areas (from the handoff, also on the home reel): « chaînes d’approvisionnement » drops "critical" and « foncier » is loose; fix at the handoff or supplement source, not only in COPS.
- it: practice area now "catene di approvvigionamento critiche"; the home reel string in `FRNT/messages/it.json` still has the shorter handoff wording. Audience pages address the reader as "voi".

**de**
- dryad sub-heading „System erfolgsabhängiger Vergütung“; „Festungsnaturschutz“; „Absicherung der Schuldendienstzahlungen“ for debt payment coverage.
