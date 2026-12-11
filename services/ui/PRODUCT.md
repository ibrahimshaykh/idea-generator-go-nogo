# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Two audiences, confirmed by Ibrahim (2026-12-10):
- **Students** choosing a course or semester project, who must fit it into their weekly hours, skills, team size and compute.
- **Indie makers and founders** deciding whether a side project or startup idea is worth building.

Both arrive with an idea, or want ideas suggested, and need a decision they can defend to someone else (a supervisor, a teammate, an examiner).

## Product Purpose
Idea Validator tells a person whether to build an idea: **GO**, **PIVOT**, **NO-GO** or **INSUFFICIENT EVIDENCE**. It scores six dimensions (demand and pain, competition, differentiation, feasibility, risk, learning) against evidence collected from GitHub, Hacker News and dev.to. It can also suggest ideas (Discover), compare saved ideas, let the user challenge a claim, and show what change would turn a result into GO. Success means the user trusts the verdict because they can see why it was reached.

## Positioning
The verdict is computed by fixed, deterministic rules, never by a language model. Models only produce scores, and every score cites the evidence cards it rests on or abstains. A neighbouring "AI idea checker" cannot truthfully claim that its verdict is reproducible to the decimal and traceable to sources.

## Operating Context
- A run can pause twice: a question for the user, and an approval request when a deep search would exceed the cost threshold (estimated cost, already spent, run cap).
- Progress streams as steps, pages, tokens and cost while agents run.
- Results are versioned: a challenge or a what-if creates a new version of the same idea.
- The app is demonstrated live on a 4-core laptop running a local Kubernetes cluster.

## Capabilities and Constraints
- Pages: sign in or create account, Profile, Validate, Discover, History (with Compare).
- Verdict card: verdict, score out of 100, stability (BORDERLINE is a stability value, never a verdict), four gates (evidence, feasibility, risk, duplicate), six dimension scores with evidence ids, evidence list, weights and sensitivity, confidence, cache-hit flag, "What would make GO" suggestions.
- The browser talks only to the gateway (`/api`). The UI must not call any other service.
- React 19, Vite, TypeScript; component tests in `services/ui/tests` must keep passing.
- Owned by Stream B (Salman); this redesign is local and must be reported to Salman.

## Brand Commitments
Name: **Idea Validator**. No logo or other binding brand assets exist.

## Evidence on Hand
Real data only: the knowledge base snapshot (`data/snapshot/cards.jsonl`, 2,151 cards) and real run results. There are no testimonials, customers, user counts or benchmarks, and none may be invented.

## Product Principles
1. Evidence first: every number on screen can be traced to its sources.
2. The rules decide, the model only scores; the UI never implies a model chose the verdict.
3. Honest about uncertainty: abstentions, insufficient evidence and borderline stability are shown plainly, not hidden.
4. The user stays in control of cost: approvals are explicit and the budget is always visible.

## Accessibility & Inclusion
Delegated to the designer: target WCAG 2.2 AA contrast and full keyboard use.
