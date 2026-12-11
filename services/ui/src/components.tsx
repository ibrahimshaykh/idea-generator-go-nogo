import { useEffect, useRef, useState, type CSSProperties, type FormEvent } from 'react'

import { dimensions, type Approval, type Card, type Dimension, type Profile, type Run, type RunEvent, type Score, type VerdictValue, type WhatIf } from './types'

export const label = (name: string) => name.replaceAll('_', ' ').replace(/^./, (letter) => letter.toUpperCase())

const baseProfile: Profile = {
  skills: [], interests: [], hours_per_week: 8, weeks_available: 8, team_size: 1, compute: 'laptop', goal: 'course_project',
}

/** Line colour for a score out of 5: holds (3+), strains (2 to 3), breaks (below 2), or abstains. */
export function tone(score: number | null): 'hold' | 'strain' | 'break' | 'abstain' {
  if (score === null) return 'abstain'
  return score >= 3 ? 'hold' : score >= 2 ? 'strain' : 'break'
}

const verdictTone: Record<VerdictValue, string> = { GO: 'hold', PIVOT: 'strain', 'NO-GO': 'break', INSUFFICIENT_EVIDENCE: 'abstain' }
const sources: Record<string, string> = { devto: 'dev.to', hackernews: 'Hacker News', github: 'GitHub', reddit: 'Reddit', producthunt: 'Product Hunt' }
export const sourceName = (source: string) => sources[source.toLowerCase()] ?? label(source)

export const verdictName = (verdict: VerdictValue) => verdict === 'INSUFFICIENT_EVIDENCE' ? 'Insufficient evidence' : verdict

/** Five countable cells for a score out of 5; a half point fills half a cell. */
export function Cells({ score }: { score: number | null }) {
  return (
    <span className={`cells ${tone(score)}`} aria-hidden="true">
      {[0, 1, 2, 3, 4].map((cell) => (
        <i key={cell} style={{ '--fill': `${Math.max(0, Math.min(1, (score ?? 0) - cell)) * 100}%` } as CSSProperties} />
      ))}
    </span>
  )
}

export function ProfileForm({ profile = baseProfile, busy, onSave }: { profile?: Profile; busy: boolean; onSave: (profile: Profile) => void }) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    if (!form.checkValidity()) return
    const data = new FormData(form)
    const list = (name: string) => String(data.get(name) || '').split(',').map((value) => value.trim()).filter(Boolean)
    onSave({
      skills: list('skills'), interests: list('interests'), hours_per_week: Number(data.get('hours_per_week')),
      weeks_available: Number(data.get('weeks_available')), team_size: Number(data.get('team_size')),
      compute: data.get('compute') as Profile['compute'], goal: data.get('goal') as Profile['goal'],
    })
  }
  return (
    <form className="form" onSubmit={submit}>
      <fieldset>
        <legend>What you bring</legend>
        <label>Skills <input name="skills" defaultValue={profile.skills.join(', ')} placeholder="Python, design, SQL" /></label>
        <label>Interests <input name="interests" defaultValue={profile.interests.join(', ')} placeholder="Education, productivity" /></label>
      </fieldset>
      <fieldset>
        <legend>Time you have</legend>
        <div className="field-row">
          <label>Hours per week <input name="hours_per_week" type="number" min="0.01" max="168" step="0.01" defaultValue={profile.hours_per_week} required /></label>
          <label>Weeks available <input name="weeks_available" type="number" min="0.01" max="104" step="0.01" defaultValue={profile.weeks_available} required /></label>
          <label>Team size <input name="team_size" type="number" min="1" max="20" defaultValue={profile.team_size} required /></label>
        </div>
      </fieldset>
      <fieldset>
        <legend>Where it runs and why</legend>
        <div className="field-row">
          <label>Compute <select name="compute" defaultValue={profile.compute}><option value="laptop">Laptop</option><option value="free_gpu">Free GPU</option><option value="paid">Paid compute</option></select></label>
          <label>Goal <select name="goal" defaultValue={profile.goal}><option value="course_project">Course project</option><option value="portfolio">Portfolio</option><option value="startup">Startup</option></select></label>
        </div>
      </fieldset>
      <button className="primary" disabled={busy}>{busy ? 'Saving…' : 'Save profile'}</button>
    </form>
  )
}

export function ApprovalModal({ approval, busy, onDecision }: {
  approval: Approval; busy: boolean; onDecision: (decision: 'approved' | 'declined') => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current
    if (!element) return
    if (typeof element.showModal === 'function') element.showModal()
    else element.open = true
    return () => { if (element.open && typeof element.close === 'function') element.close() }
  }, [])
  const after = approval.spent_usd + approval.estimated_cost_usd
  return (
    <dialog ref={dialog} aria-labelledby="approval-title" aria-describedby="approval-why" onCancel={(event) => event.preventDefault()}>
      <h2 id="approval-title">Approve deep search?</h2>
      <p id="approval-why">A deeper search reads more sources. It stays inside this run’s budget only if you approve it.</p>
      <div className="budget" aria-hidden="true">
        <span className="spent" style={{ width: `${Math.min(100, (approval.spent_usd / approval.cap_usd) * 100)}%` }} />
        <span className="ask" style={{ width: `${Math.min(100, (approval.estimated_cost_usd / approval.cap_usd) * 100)}%` }} />
      </div>
      <dl className="figures">
        <div><dt>Estimated cost</dt><dd>${approval.estimated_cost_usd.toFixed(2)}</dd></div>
        <div><dt>Already spent</dt><dd>${approval.spent_usd.toFixed(2)}</dd></div>
        <div><dt>Run cap</dt><dd>${approval.cap_usd.toFixed(2)}</dd></div>
      </dl>
      <p className="quiet">After approval this run would have spent ${after.toFixed(2)} of ${approval.cap_usd.toFixed(2)}.</p>
      <div className="actions end">
        <button autoFocus disabled={busy} onClick={() => onDecision('declined')}>Decline</button>
        <button className="primary" disabled={busy} onClick={() => onDecision('approved')}>Approve</button>
      </div>
    </dialog>
  )
}

const phases = ['Profile', 'Evidence', 'Scoring', 'Rules', 'Verdict'] as const
const phaseOf: Record<string, number> = { evidence: 1, features: 2, scoring: 2, challenge: 3, stability: 3, card: 3, verdict: 3, done: 4 }

function reachedPhase(run: Run | undefined, events: RunEvent[]): number {
  if (run?.status === 'done') return phases.length
  let reached = 0
  for (const event of events) {
    const agent = String(event.data.agent ?? event.data.tool ?? '').split('/')[0]
    reached = Math.max(reached, phaseOf[agent] ?? 0)
  }
  return reached
}

export function RunProgress({ run, events }: { run?: Run; events: RunEvent[] }) {
  const reached = reachedPhase(run, events)
  const status = run?.status || 'starting'
  const stopped = status === 'failed' || status === 'stopped_budget'
  return (
    <section className="module" aria-labelledby="progress-title">
      <div className="module-head"><h2 id="progress-title">Run progress</h2>
        <span className={`tag ${stopped ? 'break' : status === 'done' ? 'hold' : 'live'}`} role="status">{label(status)}</span></div>
      <ol className="mini-line" aria-label="Run phases">
        {phases.map((phase, index) => (
          <li key={phase} className={index < reached ? 'passed' : index === reached && !stopped ? 'current' : ''}>
            <i aria-hidden="true" /><span>{phase}</span>
          </li>
        ))}
      </ol>
      <dl className="figures">
        <div><dt>Steps</dt><dd>{run?.spent.steps ?? 0}</dd></div>
        <div><dt>Pages</dt><dd>{run?.spent.pages ?? 0}</dd></div>
        <div><dt>Tokens</dt><dd>{run?.spent.tokens ?? 0}</dd></div>
        <div><dt>Cost</dt><dd>${(run?.cost_usd ?? 0).toFixed(2)}</dd></div>
      </dl>
      {events.length > 0 && <ol className="timeline" aria-label="Run events">
        {events.slice(-6).reverse().map((event) => (
          <li key={event.id}><strong>{label(event.event)}</strong><span>{String(event.data.message || event.data.tool || event.data.agent || '')}</span></li>
        ))}
      </ol>}
    </section>
  )
}

export function WhatIfList({ choices, busy, onApply }: { choices: WhatIf[]; busy: boolean; onApply: (index: number, dimension: Dimension, score: number) => void }) {
  if (!choices.length) return null
  return <section className="module" aria-labelledby="whatif-title">
    <div className="module-head"><h2 id="whatif-title">What would make GO</h2></div>
    <ul className="rows">
      {choices.map((choice, index) => {
        const parsed = /^Raise ([a-z_]+) from ([\d.]+) to ([\d.]+)$/.exec(choice.change)
        const dimension = parsed?.[1] as Dimension | undefined
        const from = Number(parsed?.[2])
        const score = Number(parsed?.[3])
        return <li key={choice.change} className="whatif">
          <div>
            <strong>{choice.change.replaceAll('_', ' ')}</strong>
            {parsed && <span className="shift"><Cells score={from} /><svg viewBox="0 0 24 12" aria-hidden="true"><path d="M2 6h18m-5-4 5 4-5 4" /></svg><Cells score={score} /></span>}
          </div>
          <span className={`projected ${verdictTone[choice.new_verdict]}`}>Projected {choice.new_verdict} · {choice.new_score.toFixed(1)}/100</span>
          {dimension && dimensions.includes(dimension) && score >= 0 && score <= 5 &&
            <button disabled={busy} onClick={() => onApply(index, dimension, score)}>Apply as a new version</button>}
        </li>
      })}
    </ul>
  </section>
}

function Station({ item, selected, onSelect }: { item: Score; selected: boolean; onSelect: () => void }) {
  return (
    <li className={`station ${tone(item.score)}`}>
      <button aria-pressed={selected} onClick={onSelect}>
        <i aria-hidden="true" />
        <span className="name">{label(item.dimension)}</span>
        <span className="value">{item.score === null ? 'Abstained' : item.score.toFixed(1)}</span>
      </button>
    </li>
  )
}

export function VerdictCard({ card, cacheHit, onChallenge }: { card: Card; cacheHit?: boolean; onChallenge?: (dimension: Dimension) => void }) {
  const insufficient = card.verdict === 'INSUFFICIENT_EVIDENCE'
  const ordered = dimensions.map((dimension) => card.scores.find((item) => item.dimension === dimension)).filter((item): item is Score => !!item)
  const [chosen, setChosen] = useState<Dimension | undefined>(ordered.find((item) => item.score !== null)?.dimension ?? ordered[0]?.dimension)
  const active = ordered.find((item) => item.dimension === chosen)
  const byId = new Map(card.evidence.map((item) => [item.evidence_id, item]))
  const weightTotal = Object.values(card.weights).reduce((sum, value) => sum + value, 0) || 1
  return (
    <article className={`verdict ${verdictTone[card.verdict]}`} aria-labelledby="verdict-title">
      <header className="terminus">
        <div className="terminus-mark" aria-hidden="true" />
        <div className="terminus-text">
          <span className="meta">Version {card.version}{cacheHit ? ` · cached result, rubrics ${card.versions.rubrics}` : ''}</span>
          <h2 id="verdict-title">{verdictName(card.verdict)}</h2>
        </div>
        <div className="terminus-figures">
          {!insufficient && card.score !== null && <strong className="score">{card.score.toFixed(1)}<small>/100</small></strong>}
          {card.stability === 'BORDERLINE' && <span className="tag strain">Borderline</span>}
          {card.confidence !== null && <span className="meta">Confidence {Math.round(card.confidence * 100)}%</span>}
        </div>
      </header>

      {insufficient && <p className="callout">{card.gate_detail.evidence || card.gate_detail.confidence || 'More independent evidence is needed.'}</p>}

      <ul className="gates" aria-label="Verdict gates">
        {Object.entries(card.gates).map(([gate, state]) => <li key={gate} className={state === 'pass' ? 'hold' : state === 'fail' ? 'break' : 'abstain'} title={card.gate_detail[gate]}>
          <span>{label(gate)}</span><strong>{label(state)}</strong>
        </li>)}
      </ul>

      {ordered.length > 0 && <>
        <ol className="line" aria-label="Six scores, pick one to read its evidence">
          {ordered.map((item) => <Station key={item.dimension} item={item} selected={item.dimension === chosen} onSelect={() => setChosen(item.dimension)} />)}
        </ol>
        {active && <section className={`stop ${tone(active.score)}`} aria-live="polite" aria-label={`${label(active.dimension)} evidence`}>
          <div className="stop-head">
            <div><h3>{label(active.dimension)}</h3><span className="meta">{active.score === null ? 'Abstained' : `${active.score.toFixed(1)}/5`} · confidence {Math.round(active.confidence * 100)}% · weight {card.weights[active.dimension]}%</span></div>
            <Cells score={active.score} />
          </div>
          <p className="reason">{active.reason}</p>
          {active.evidence_ids.length > 0 ? <ul className="branch">
            {active.evidence_ids.map((id) => {
              const item = byId.get(id)
              return <li key={id}>
                <a className="evidence-id" href={`#evidence-${id.replace('#', '-')}`}>{id}</a>
                {item && <><p>{item.quote}</p><a className="source" href={item.url} target="_blank" rel="noreferrer">{sourceName(item.source)}</a></>}
              </li>
            })}
          </ul> : <p className="quiet">No evidence was cited, so this score abstained.</p>}
          {onChallenge && active.evidence_ids.length > 0 && <button onClick={() => onChallenge(active.dimension)}>Challenge claim</button>}
        </section>}
      </>}

      {card.evidence.length > 0 && <details>
        <summary>Evidence ({card.evidence.length})</summary>
        <ul className="evidence-list">{card.evidence.map((item) => <li id={`evidence-${item.evidence_id.replace('#', '-')}`} key={item.evidence_id}>
          <span className="evidence-id">{item.evidence_id}</span><p>{item.quote}</p>
          <a className="source" href={item.url} target="_blank" rel="noreferrer">{sourceName(item.source)}</a>
        </li>)}</ul>
      </details>}
      <details>
        <summary>Weights and sensitivity</summary>
        <ul className="weights">{Object.entries(card.weights).map(([dimension, weight]) => <li key={dimension}>
          <span>{label(dimension)}</span><span className="bar"><i style={{ width: `${(weight / weightTotal) * 100}%` }} /></span><strong>{weight}%</strong>
        </li>)}</ul>
        <dl className="figures">
          <div><dt>GO threshold</dt><dd>{card.thresholds.T_go}</dd></div>
          <div><dt>NO-GO threshold</dt><dd>{card.thresholds.T_no}</dd></div>
          <div><dt>Dimension floor</dt><dd>{card.thresholds.floor}</dd></div>
          <div><dt>Engine</dt><dd>{card.versions.engine}</dd></div>
        </dl>
        <p className="quiet">{card.sensitivity.flipped} of {card.sensitivity.runs} sensitivity runs changed the verdict. The verdict comes from fixed rules; no model decides it.</p>
      </details>
    </article>
  )
}
