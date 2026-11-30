OWNER: Salman
STATUS: FROZEN
MODULE: M8 Idea Generator agents -- `services/ideation/` (8005, DNS `ideation`), prompts `prompts/stream-b/ideation/`
SOURCES: Description M8, 3.1, Figure 2; Guide 7, 12

# M8 -- Ideator, Gap Analyst, Skeptic debate

## Must have (verbatim)
Limited debate rounds, every idea cites its gap evidence, ideas defeated with evidence are dropped.

## Agents (each its own versioned prompt file, output schema and tool allow-list)
| Agent | Input | Tools | Output (validated JSON) |
|---|---|---|---|
| **Ideator** | profile (skills, hours, team, compute, goal, interests), niche, gaps from M7 | `search_kb`, `get_gaps` | `{ideas:[{title, text, gap_ids:[...], evidence_ids:[...], target_user, core_features:[...], est_effort_hours}]}` |
| **Gap Analyst** | idea draft, niche | `search_kb` (complaints), `get_gaps` | `{idea_id, gap_check:{supported:bool, missing_features:[...], complaint_evidence_ids:[...]}, suggested_edits}` |
| **Skeptic** | idea + evidence | `search_kb`, `check_competitor` (KB) | `{idea_id, objections:[{claim, dimension, evidence_ids, severity}]}` -- must argue the OPPOSITE case and **cite evidence for every objection** |
| **Critic (M12)** | objections | M12 `/check` | keeps only objections whose evidence supports them |

## Loop (Figure 2) -- steps 3-6 repeat, **hard cap 3 rounds**
`round = 1..3`: Ideator proposes/revises -> Gap Analyst adds complaints and missing features (M6/M7) -> Skeptic objects -> Critic filters. An idea is **dropped** when an objection survives the Critic with severity `fatal` (e.g. identical product exists for the same user, legal/safety blocker) or when two surviving objections hit `competition`/`differentiation` and the Ideator cannot revise the idea to answer them with new evidence. `rounds_used <= 3` always; the orchestrator enforces the cap too (harness/07). Survivors (max `max_ideas`) go to Validate (M9-M11) in parallel; Discover returns them **ranked by M11 score** with verdict + one-line reason.
Hard rules enforced in code (not only prompts):
1. **Every idea cites gap evidence**: `gap_ids` non-empty and each exists in `analyst /gaps`; `evidence_ids` non-empty and each resolves in the KB. Ideas failing this are discarded before the Skeptic sees them.
2. **No renamed clones (Guide 12 #7)**: `core_features` + `target_user` are compared with KB cards (embedding cosine > 0.88 on features string AND same customer) -> if matched, the idea is dropped with the matching card named, unless it states a differentiating feature absent from that card.
3. **Respect the student's hours**: `est_effort_hours <= 0.9 * available_hours` else revise or drop (the feasibility gate would NO-GO it anyway; do not waste a validation).
4. Budget: each agent call is traced and counted against the Discover caps; round cap and cost cap both stop the loop (with approval prompt above `approval_required_above_usd`).
5. Fetched/KB text is passed in a delimited `<data>` block; agents' system prompts state it is untrusted data (M12 defence layer 3).

## Interfaces
`POST /debate` (harness/04), `/health`, `/ready` (KB + analyst + model endpoint reachable). Models: hosted LLM via env `HOSTED_MODEL_*` (the fine-tuned scorer is NOT used for generation).

## Tests (replay, no live model -- harness/17 fixtures)
3-round cap with an adversarial fake Ideator that never converges (stops at round 3); defeated idea absent from output and listed in `dropped` with evidence ids; idea without gap evidence rejected; clone detection (renamed copy of a KB card dropped); idea exceeding hours dropped; Skeptic objection without evidence ignored; prompts versioned in `prompts/stream-b/ideation/*.md` with version header.

## Done when
A Discover run on the cluster returns >= 3 ranked ideas each showing `gap_ids`, evidence links and a verdict; one dropped idea is visible in the trace with its defeating evidence.
