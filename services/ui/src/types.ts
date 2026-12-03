export const dimensions = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'] as const
export type Dimension = typeof dimensions[number]
export type VerdictValue = 'GO' | 'PIVOT' | 'NO-GO' | 'INSUFFICIENT_EVIDENCE'

export type Profile = {
  skills: string[]
  hours_per_week: number
  weeks_available: number
  team_size: number
  compute: 'laptop' | 'free_gpu' | 'paid'
  goal: 'course_project' | 'portfolio' | 'startup'
  interests: string[]
  profile_version?: number
}

export type Evidence = { evidence_id: string; quote: string; url: string; source: string }
export type Score = { dimension: Dimension; score: number | null; confidence: number; reason: string; evidence_ids: string[] }
export type WhatIf = { change: string; new_score: number; new_verdict: VerdictValue }
export type Card = {
  idea_id: string
  version: number
  verdict: VerdictValue
  stability: 'STABLE' | 'BORDERLINE'
  score: number | null
  confidence: number | null
  gates: Record<string, string>
  gate_detail: Record<string, string>
  scores: Score[]
  weights: Record<Dimension, number>
  thresholds: { T_go: number; T_no: number; floor: number }
  evidence: Evidence[]
  what_would_make_go: WhatIf[]
  sensitivity: { runs: number; flipped: number; flips: Array<Record<string, string | number>> }
  versions: { engine: string; rubrics: string; profile_weights: string }
}

export type Approval = { approval_id: string; action: string; estimated_cost_usd: number; spent_usd: number; cap_usd: number }
export type Question = { question_id: string; text: string; why_it_changes_result: string }
export type RunEvent = { id: number; event: string; data: Record<string, unknown> }
export type Idea = { idea_id: string; title: string; text: string; card: Card }
export type Run = {
  run_id: string
  status: 'running' | 'done' | 'failed' | 'stopped_budget' | 'awaiting_answer' | 'awaiting_approval'
  spent: { tokens: number; pages: number; steps: number }
  cost_usd: number
  result?: Card | { ideas: Idea[]; reason?: string }
  pending_approval?: Approval
  pending_question?: Question
  cache_hit?: boolean
}

export type IdeaSummary = { idea_id: string; title: string; latest_version: number; verdict: VerdictValue | null; score: number | null }
export type IdeaVersion = { version: number; created_at: string; verdict: VerdictValue | null; score: number | null }
export type Comparison = {
  a_verdict: VerdictValue
  b_verdict: VerdictValue
  dimensions: { dimension: Dimension; a: Pick<Score, 'score' | 'confidence'>; b: Pick<Score, 'score' | 'confidence'> }[]
}
