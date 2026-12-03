import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

import { apiBase, parseEvent } from '../src/api'
import { ApprovalModal, ProfileForm, RunProgress, VerdictCard, WhatIfList } from '../src/components'
import { dimensions, type Card, type VerdictValue } from '../src/types'

afterEach(() => {
  cleanup()
  delete window.__CONFIG__
})

function card(verdict: VerdictValue): Card {
  return {
    idea_id: 'idea_1', version: 1, verdict, stability: 'BORDERLINE', score: 72.5, confidence: 0.8,
    gates: { evidence: 'pass' }, gate_detail: { evidence: 'Only two independent sources were found.' },
    evidence: [], scores: [], what_would_make_go: [],
    weights: Object.fromEntries(dimensions.map((dimension) => [dimension, 20])) as Card['weights'],
    thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
    sensitivity: { runs: 14, flipped: 2, flips: [] }, versions: { engine: 'm11@v1', rubrics: 'r1', profile_weights: 'w1' },
  }
}

it.each(['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'] as const)('VerdictCard renders %s with a separate stability label', (verdict) => {
  render(<VerdictCard card={card(verdict)} />)
  expect(screen.getByRole('heading', { name: verdict === 'INSUFFICIENT_EVIDENCE' ? 'Insufficient evidence' : verdict })).toBeTruthy()
  expect(screen.getByText('Borderline')).toBeTruthy()
  if (verdict === 'INSUFFICIENT_EVIDENCE') {
    expect(screen.queryByText('72.5')).toBeNull()
    expect(screen.getByText('Only two independent sources were found.')).toBeTruthy()
  }
})

it('ApprovalModal sends the selected decision', () => {
  const choose = vi.fn()
  render(<ApprovalModal busy={false} approval={{ approval_id: 'a', action: 'deep_search', estimated_cost_usd: 0.21, spent_usd: 0.03, cap_usd: 0.3 }}
    onDecision={choose} />)
  expect(screen.getByRole('dialog', { name: 'Approve deep search?' })).toBeTruthy()
  expect(screen.getByText('$0.21')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Approve' }))
  expect(choose).toHaveBeenCalledWith('approved')
})

it('ProfileForm rejects an invalid week count and sends a valid profile', () => {
  const save = vi.fn()
  render(<ProfileForm busy={false} onSave={save} />)
  const weeks = screen.getByRole('spinbutton', { name: 'Weeks available' })
  const form = (weeks as HTMLInputElement).form!
  fireEvent.change(weeks, { target: { value: '0' } })
  fireEvent.submit(form)
  expect(save).not.toHaveBeenCalled()
  fireEvent.change(weeks, { target: { value: '6' } })
  fireEvent.submit(form)
  expect(save).toHaveBeenCalledWith(expect.objectContaining({ weeks_available: 6, team_size: 1 }))
})

it('RunProgress renders parsed events and spend', () => {
  const event = parseEvent('id: 4\nevent: agent_started\ndata: {"agent":"evidence"}')!
  render(<RunProgress run={{ run_id: 'run_1', status: 'running', cost_usd: 0.09, spent: { pages: 4, tokens: 200, steps: 2 } }} events={[event]} />)
  expect(screen.getByText('Agent started')).toBeTruthy()
  expect(screen.getByText('evidence')).toBeTruthy()
  expect(screen.getByText('$0.09')).toBeTruthy()
  expect(parseEvent(': ping')).toBeUndefined()
})

it('WhatIfList applies the dimension target', () => {
  const apply = vi.fn()
  render(<WhatIfList choices={[{ change: 'Raise demand_pain from 2.0 to 3.0', new_score: 74, new_verdict: 'GO' }]} busy={false} onApply={apply} />)
  fireEvent.click(screen.getByRole('button', { name: 'Apply as a new version' }))
  expect(apply).toHaveBeenCalledWith(0, 'demand_pain', 3)
})

it('loads a same-origin API base at runtime', () => {
  window.__CONFIG__ = { apiBase: '/internal-api/' }
  expect(apiBase()).toBe('/internal-api')
  window.__CONFIG__ = { apiBase: 'https://backend.example.org/' }
  expect(apiBase()).toBe('/api')
})
