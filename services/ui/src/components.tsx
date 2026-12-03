import { useEffect, useRef, type FormEvent } from 'react'

import { dimensions, type Approval, type Card, type Dimension, type Profile, type Run, type RunEvent, type WhatIf } from './types'

export const label = (name: string) => name.replaceAll('_', ' ').replace(/^./, (letter) => letter.toUpperCase())

const baseProfile: Profile = {
  skills: [], interests: [], hours_per_week: 8, weeks_available: 8, team_size: 1, compute: 'laptop', goal: 'course_project',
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
    <form className="stack" onSubmit={submit}>
      <label>Skills <input name="skills" defaultValue={profile.skills.join(', ')} placeholder="Python, design, SQL" /></label>
      <label>Interests <input name="interests" defaultValue={profile.interests.join(', ')} placeholder="Education, productivity" /></label>
      <div className="field-row">
        <label>Hours per week <input name="hours_per_week" type="number" min="0.01" max="168" step="0.01" defaultValue={profile.hours_per_week} required /></label>
        <label>Weeks available <input name="weeks_available" type="number" min="0.01" max="104" step="0.01" defaultValue={profile.weeks_available} required /></label>
        <label>Team size <input name="team_size" type="number" min="1" max="20" defaultValue={profile.team_size} required /></label>
      </div>
      <div className="field-row">
        <label>Compute <select name="compute" defaultValue={profile.compute}><option value="laptop">Laptop</option><option value="free_gpu">Free GPU</option><option value="paid">Paid compute</option></select></label>
        <label>Goal <select name="goal" defaultValue={profile.goal}><option value="course_project">Course project</option><option value="portfolio">Portfolio</option><option value="startup">Startup</option></select></label>
      </div>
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
  return (
    <dialog ref={dialog} aria-labelledby="approval-title" onCancel={(event) => event.preventDefault()}>
      <h2 id="approval-title">Approve deep search?</h2>
      <dl className="data-grid">
        <div><dt>Estimated cost</dt><dd>${approval.estimated_cost_usd.toFixed(2)}</dd></div>
        <div><dt>Already spent</dt><dd>${approval.spent_usd.toFixed(2)}</dd></div>
        <div><dt>Run cap</dt><dd>${approval.cap_usd.toFixed(2)}</dd></div>
      </dl>
      <div className="actions">
        <button autoFocus disabled={busy} onClick={() => onDecision('declined')}>Decline</button>
        <button className="primary" disabled={busy} onClick={() => onDecision('approved')}>Approve</button>
      </div>
    </dialog>
  )
}

export function RunProgress({ run, events }: { run?: Run; events: RunEvent[] }) {
  return (
    <section className="panel stack" aria-labelledby="progress-title">
      <div className="section-title"><h2 id="progress-title">Run progress</h2><span className="state" role="status">{label(run?.status || 'starting')}</span></div>
      <dl className="data-grid">
        <div><dt>Steps</dt><dd>{run?.spent.steps ?? 0}</dd></div>
        <div><dt>Pages</dt><dd>{run?.spent.pages ?? 0}</dd></div>
        <div><dt>Tokens</dt><dd>{run?.spent.tokens ?? 0}</dd></div>
        <div><dt>Cost</dt><dd>${(run?.cost_usd ?? 0).toFixed(2)}</dd></div>
      </dl>
      {events.length > 0 && <ol className="timeline" aria-label="Run events">
        {events.slice(-8).reverse().map((event) => (
          <li key={event.id}><strong>{label(event.event)}</strong><span>{String(event.data.message || event.data.tool || event.data.agent || '')}</span></li>
        ))}
      </ol>}
    </section>
  )
}

export function WhatIfList({ choices, busy, onApply }: { choices: WhatIf[]; busy: boolean; onApply: (index: number, dimension: Dimension, score: number) => void }) {
  if (!choices.length) return null
  return <section className="stack"><h3>What would make GO</h3><ul className="result-list">
    {choices.map((choice, index) => {
      const parsed = /^Raise ([a-z_]+) from [\d.]+ to ([\d.]+)$/.exec(choice.change)
      const dimension = parsed?.[1] as Dimension | undefined
      const score = Number(parsed?.[2])
      return <li key={choice.change}>
        <div><strong>{choice.change.replaceAll('_', ' ')}</strong><span>Projected {choice.new_verdict} · {choice.new_score.toFixed(1)}/100</span></div>
        {dimension && dimensions.includes(dimension) && score >= 0 && score <= 5 &&
          <button disabled={busy} onClick={() => onApply(index, dimension, score)}>Apply as a new version</button>}
      </li>
    })}
  </ul></section>
}

export function VerdictCard({ card, cacheHit, onChallenge }: { card: Card; cacheHit?: boolean; onChallenge?: (dimension: Dimension) => void }) {
  const insufficient = card.verdict === 'INSUFFICIENT_EVIDENCE'
  return (
    <article className="panel stack verdict-card">
      <header className="section-title">
        <div><span className="eyeline">Version {card.version}</span><h2>{insufficient ? 'Insufficient evidence' : card.verdict}</h2></div>
        {card.stability === 'BORDERLINE' && <span className="state amber">Borderline</span>}
        {!insufficient && card.score !== null && <strong className="headline-score">{card.score.toFixed(1)}<small>/100</small></strong>}
      </header>
      {cacheHit && <span className="state">Cached · rubrics {card.versions.rubrics}</span>}
      {insufficient && <p className="notice">{card.gate_detail.evidence || card.gate_detail.confidence || 'More independent evidence is needed.'}</p>}
      <ul className="gates" aria-label="Verdict gates">
        {Object.entries(card.gates).map(([gate, state]) => <li key={gate} title={card.gate_detail[gate]}><strong>{label(gate)}</strong>{label(state)}</li>)}
      </ul>
      <ol className="score-list">
        {card.scores.map((item) => <li key={item.dimension}>
          <div className="section-title"><strong>{label(item.dimension)}</strong><span>{item.score === null ? 'Abstained' : `${item.score.toFixed(1)}/5`}</span></div>
          {item.score !== null && <progress value={item.score} max={5} aria-label={label(item.dimension)} />}
          <p>{item.reason}</p>
          <div className="actions">
            {item.evidence_ids.map((id) => <a key={id} href={`#evidence-${id.replace('#', '-')}`}>{id}</a>)}
            {onChallenge && item.evidence_ids.length > 0 && <button onClick={() => onChallenge(item.dimension)}>Challenge claim</button>}
          </div>
        </li>)}
      </ol>
      {card.evidence.length > 0 && <details><summary>Evidence ({card.evidence.length})</summary>
        <ul className="evidence-list">{card.evidence.map((item) => <li id={`evidence-${item.evidence_id.replace('#', '-')}`} key={item.evidence_id}>
          <p>{item.quote}</p><a href={item.url} target="_blank" rel="noreferrer">{label(item.source)} · {item.evidence_id}</a>
        </li>)}</ul>
      </details>}
      <details><summary>Weights and sensitivity</summary>
        <dl className="data-grid">
          {Object.entries(card.weights).map(([dimension, weight]) => <div key={dimension}><dt>{label(dimension)}</dt><dd>{weight}%</dd></div>)}
          <div><dt>GO threshold</dt><dd>{card.thresholds.T_go}</dd></div>
          <div><dt>NO-GO threshold</dt><dd>{card.thresholds.T_no}</dd></div>
          <div><dt>Dimension floor</dt><dd>{card.thresholds.floor}</dd></div>
        </dl>
        <p>{card.sensitivity.flipped} of {card.sensitivity.runs} sensitivity runs changed the verdict.</p>
      </details>
    </article>
  )
}
