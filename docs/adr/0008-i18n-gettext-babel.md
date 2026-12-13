# ADR-0008: Localization via gettext catalogs + Babel extraction (EN default, DE, ES)

**Status:** accepted · **Date:** 2026-12-13

## Context

The UI must be translatable into German and Spanish with full coverage checks, language-independent
enums/API, and no runtime cloud translation of static strings. Options considered: a custom
JSON-per-language dict, Flask-Babel style integration, or stdlib gettext + Babel for extraction.

## Decision

- **Catalogs:** gettext `.po`/`.mo` under `src/slopguard/locales/<lang>/LC_MESSAGES/messages.*`.
  `.mo` is compiled at app startup if the `.po` is newer (`src/slopguard/i18n.py`).
- **Extraction:** Babel (`pybabel extract -F babel.cfg`) with a small custom extractor
  (`scripts/i18n_extract.py`) for `{{ _('...') }}` in Jinja2 templates, plus Babel's built-in
  Python extractor for label phrases in `src/slopguard/labels.py`. Wrapper: `scripts/i18n.sh`.
- **Translations:** human-reviewed dicts in `scripts/i18n_translations.py`, applied by
  `scripts/i18n_apply.py`, which fails on missing or orphaned keys.
- **Runtime:** per-request language from the `sg_lang` cookie (contextvar), installed as Jinja2
  globals `_` / filters. Date/number formatting is locale-aware via simple formatters.
- **Coverage enforcement:** `tests/test_i18n.py` re-extracts all msgids and asserts every msgid
  has a non-empty translation in de and es, with no orphaned catalog keys.

## Consequences

+ Industry-standard tooling, diff-friendly `.po` files, plural support available if needed,
  automated coverage gate in CI.
+ Interface language is independent of message language; original message content is never
  translated or modified.
− Signal evidence descriptions (technical strings generated in `signals/`) remain English;
  user-facing reason codes and labels are translated via `reason_label`/label filters. Documented
  in LIMITATIONS.md.
