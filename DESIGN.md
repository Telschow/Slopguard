# DESIGN.md — SlopGuard visual identity and design system

Status: committed direction (v1). Applies to the server-rendered Jinja2 UI. The pre-redesign
look is retained only as evidence/anti-reference in `git tag baseline-pre-redesign`.

## Directions evaluated

| | A — "Ledger" (chosen) | B — "Observatory" |
|---|---|---|
| Mood | Calm paper-white workspace, ink text, one deep-green accent | Dark-first charcoal, phosphor-green accents, monospace data |
| Metaphor | A triage desk / ledger of communications | A security console |
| Fit | Non-technical professionals use this in daylight offices; security warnings must be visible without alarming the whole UI | Appeals to engineers; risks "hacker cosplay" and alarm-fatigue |
| Verdict | **Chosen**: serves the principal question ("what deserves my attention, and why?") with dense, scannable rows and a quiet inspector panel | Rejected for the primary UI; dark theme still offered as an option (see themes) |

## Philosophy

Professional, restrained, technically credible, privacy-conscious, calm, efficient, accessible.
The UI is a workspace, not a marketing page: information density is high but every element carries
information. No decorative elements.

## Visual identity

- Typeface: **Inter** (self-hosted variable font, `static/fonts/`), with `font-feature-settings`
  for tabular numerals on metrics. Fallback stack: system-ui.
- Color: paper-white surfaces, ink foreground, a single accent (pine green `#1d6f4f`), semantic
  colors only for risk levels (amber/red), all meeting WCAG AA contrast (see tokens).
- No gradients, no glassmorphism, no emoji/sparkle icons, no one-sided accent bars, no card
  grids as page structure, no fake confidence percentages, no decorative charts.

## Tokens

```css
/* light (default) */
--bg: #fafaf9; --surface: #ffffff; --surface-2: #f4f4f2; --line: #e5e4e0;
--fg: #1c1c1a; --muted: #6b6b66; --accent: #1d6f4f; --accent-fg: #ffffff;
--warn: #9a6a00; --warn-bg: #fdf3d7; --danger: #b3261e; --danger-bg: #fdecea;
--ok: #1d6f4f; --radius: 6px; --space: 4px (base unit);
/* dark */
[data-theme="dark"] { --bg: #141413; --surface: #1d1d1b; --surface-2: #242422; --line: #2e2e2b;
  --fg: #ececea; --muted: #a3a39c; --accent: #4cc38a; ... }
```

Semantic risk levels map to badge styles: critical/high → danger, moderate → warn, else muted.

## Typography scale

- Page title: 20px/600. Section heading: 15px/600. Body: 14px/1.5 (measure ≤ 75ch in reading
  panes). Small/meta: 12px. Mono (ui-monospace) only for IDs, hashes, reason codes, metrics.

## Layout rules

- Compact top nav (48px): brand, primary nav (Queue, All messages, Analyze, Demo, Evaluation,
  Settings), right side: protection status pill, language + theme controls, sign out.
- **Queue is the home view** (`/`): two-pane workspace — message list (left, ~420px) + inspector
  (right). List rows are dense (sender, subject, time, risk badge, action). Filters and search
  above the list. Categories as segmented tabs, never hiding messages (an "All" tab always exists).
- Tables for evaluation/metrics; inspector panels for message detail. No hero metric blocks.

## Components

- Buttons: solid accent for primary, bordered for secondary; focus ring `outline: 2px solid var(--accent)` offset 2px.
- Badges: small uppercase-free pills with semantic colors; always informational.
- Empty/loading/error states required on every page; errors name the problem and recovery.
- Icons: inline SVG, Lucide stroke style (1.5px), locally hosted (no CDN), with `aria-hidden`
  and adjacent labels.

## Accessibility (WCAG 2.2 AA)

- Contrast ≥ 4.5:1 body, ≥ 3:1 large; visible focus everywhere; keyboard-operable list +
  inspector (arrow keys move selection, Enter opens); `aria-live` on async results; form labels;
  reduced-motion respected (`@media (prefers-reduced-motion: reduce)` kills transitions);
  skip link to main content.

## Themes

Light default; dark via `prefers-color-scheme` or manual toggle; persisted in a cookie + user
preference; both ship in the same CSS via tokens.

## Responsive

- ≥1280px: two-pane queue. 768–1279: single pane, inspector slides over. ≤767 (incl. 390):
  stacked, list full width, inspector full-screen; nav collapses to essentials.

## Localization

- UI locales: EN (source), DE, ES via gettext catalogs (`src/slopguard/locales/`), extracted with
  Babel from Jinja2 templates; coverage enforced by tests. See ADR-0008.
- Date/time/number formatting per locale. Interface language independent of message language;
  original message content never translated or altered.
- German expansion: layouts use flexible widths, truncation with ellipsis + title tooltip; no
  fixed-width text assumptions.

## Writing

- Sentence case, plain language, no marketing adjectives. Controls name their action.
- Security copy: "Suspicious — verify before acting", never "fraud confirmed".
- Enum values are never shown raw to users; reason codes render as translated phrases.

## Anti-patterns (explicitly banned)

Purple-blue gradients, glassmorphism, card-grid page scaffolds, hero metric blocks, sparkle/emoji
icons, decorative shadows, oversized headings, fake percentages, decorative charts, status badges
without information, dead buttons, placeholder charts, marketing copy.
