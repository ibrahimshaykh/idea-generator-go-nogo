# Design: Idea Validator UI

The interface is a **line diagram**. A validation run is a transit line: the six scores are stations, the fixed rules are the interchange, and the verdict is the terminus. Every visual decision below supports one product promise: each score can be traced to the evidence cards behind it.

Source of truth: `src/styles.css` (tokens in `:root`) and `src/components.tsx`.

## Colour

Colour carries meaning only. Never use a line colour for decoration.

| Token | Value | Meaning |
|---|---|---|
| `--ground` | `#f6f6f3` | page ground |
| `--paper` | `#ffffff` | modules, verdict card, inputs |
| `--ink` | `#15171c` | text, primary buttons, terminus ring |
| `--ink-2` / `--ink-3` | `#474c57` / `#6b707b` | secondary and tertiary text (both pass WCAG AA on paper) |
| `--hair` / `--hair-2` | `#e2e2dd` / `#cfd0ca` | hairlines and control borders |
| `--rail` | `#15171c` | navigation rail |
| `--hold` | `#0b7a52` | score 3 or more, GO, passed gates, current page |
| `--strain` / `--strain-ink` | `#e0a01a` / `#865a00` | score 2 to under 3, PIVOT (use `-ink` for text) |
| `--break` | `#c8341f` | score under 2, NO-GO, failed gates, errors |
| `--abstain` | `#9aa0aa` | abstained score, INSUFFICIENT EVIDENCE (drawn dashed on the line) |
| `--branch` | `#2f5fd0` | evidence: ids, links, the evidence branch, focus rings |

`tone(score)` in `components.tsx` is the only place that maps a score to hold, strain, break or abstain.

## Type

- **Overpass Variable** (highway-signage sans, self-hosted via `@fontsource-variable/overpass`) for everything.
- **Overpass Mono 500** only for evidence ids (`card_…#cN`), which are data.
- Weights: 400 body, 700 labels and buttons, 800 headings and figures. Tabular numerals everywhere.
- Scale: page title `clamp(1.9rem, 3vw, 2.6rem)`; verdict word `clamp(2rem, 4vw, 3.2rem)`; module headings 1.12rem; body 15px / 1.5.
- Section labels inside forms use `legend` in small caps-style uppercase; no eyebrows above headings.

## Components

- **Rail:** dark, sticky, ring-station markers on nav items (filled green ring = current page), profile summary at the bottom. Becomes a top bar under 760px.
- **Module:** white panel, 1px hairline, 10px radius, no shadow. Nested modules are not allowed.
- **Run progress:** five phases (Profile, Evidence, Scoring, Rules, Verdict) on a short line, lit from live run events; spend figures in one row of four.
- **Verdict card:** terminus ring (ink ring with a verdict-coloured outer ring), verdict word in its colour, score /100, Borderline tag (stability, never a verdict), confidence; gates as four tinted chips; then **the line**: six stations, each segment coloured by `tone()`, abstained segments dashed. The pressed station opens **the stop** beneath it: score cells, reason, the blue evidence branch with real quotes and sources, and Challenge claim.
- **Cells:** five 12px cells per score; a half point fills half a cell. Used in the stop, What would make GO (from and to), and Compare.
- **Rows:** hairline-separated lists for ideas, what-ifs and versions; verdict chips tinted by verdict.
- **Version line:** history versions drawn as stations on a vertical line.
- **Approval dialog:** budget bar (spent in ink, the request in strain), three figures, Decline focused by default.

## Motion

One authored moment: when a verdict arrives, the line draws itself station by station (90 ms apart) and the terminus ring arrives last. Live phases pulse gently while running. Everything else is a short state transition (`cubic-bezier(.16, 1, .3, 1)`). `prefers-reduced-motion` turns all animation off.

## Rules

- The browser calls only `/api` (the gateway).
- Never show a number, quote or source that did not come from the API.
- Keep the component tests in `tests/components.test.tsx` green: verdict headings, the single "Borderline" label, the approval dialog name and figures, the profile spinbuttons, the run event labels, and "Apply as a new version".
