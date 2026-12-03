import { useEffect, useState, type FormEvent } from 'react'

import { ApiError, request, runEvents } from './api'
import { ApprovalModal, ProfileForm, RunProgress, VerdictCard, WhatIfList, label } from './components'
import type { Card, Comparison, Dimension, IdeaSummary, IdeaVersion, Profile, Run, RunEvent } from './types'

type Page = 'validate' | 'discover' | 'history' | 'profile'
const pages: Page[] = ['validate', 'discover', 'history', 'profile']
const terminal = new Set(['done', 'failed', 'stopped_budget'])
const message = (failure: unknown) => failure instanceof Error ? failure.message : 'Something went wrong.'
const nap = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms))

function useRun(runId: string, token: string) {
  const [run, setRun] = useState<Run>()
  const [events, setEvents] = useState<RunEvent[]>([])
  const [problem, setProblem] = useState('')
  useEffect(() => {
    setRun(undefined)
    setEvents([])
    setProblem('')
    if (!runId || !token) return
    const controller = new AbortController()
    const signal = controller.signal
    let cursor = 0

    async function poll() {
      while (!signal.aborted) {
        try {
          const next = await request<Run>(`/runs/${runId}`, { token, signal })
          if (signal.aborted) return
          setRun(next)
          setProblem('')
          if (terminal.has(next.status)) {
            controller.abort()
            return
          }
        } catch (error) {
          if (!signal.aborted) setProblem(message(error))
          if (error instanceof ApiError && [401, 403, 404, 410].includes(error.status)) {
            controller.abort()
            return
          }
        }
        await nap(1500)
      }
    }

    async function connect() {
      for (let attempt = 0; attempt < 3 && !signal.aborted; attempt++) {
        try {
          await runEvents(runId, token, cursor, signal, (event) => {
            if (signal.aborted || event.id <= cursor) return
            cursor = event.id
            setEvents((previous) => [...previous.slice(-69), event])
          })
        } catch (error) {
          if (error instanceof ApiError && [401, 403, 404, 410].includes(error.status)) return
        }
        if (!signal.aborted) await nap(500 * 2 ** attempt)
      }
    }
    void poll()
    void connect()
    return () => controller.abort()
  }, [runId, token])
  return { run, events, problem }
}

function Account({ onAuth }: { onAuth: (token: string, isNew: boolean) => void }) {
  const [isNew, setIsNew] = useState(false)
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setBusy(true)
    setFailure('')
    try {
      const account = await request<{ token: string }>(isNew ? '/auth/register' : '/auth/login', {
        method: 'POST', body: { email: data.get('email'), password: data.get('password') },
      })
      onAuth(account.token, isNew)
    } catch (error) {
      setFailure(message(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="account-layout">
      <div className="account-intro">
        <span className="brand"><span aria-hidden="true" /> Idea Validator</span>
        <h1>Choose your next project with evidence.</h1>
        <p>Evaluate an idea against your team’s time and skills, or discover alternatives backed by real sources.</p>
      </div>
      <section className="panel stack">
        <h2>{isNew ? 'Create an account' : 'Sign in'}</h2>
        {failure && <p className="error" role="alert">{failure}</p>}
        <form className="stack" onSubmit={submit}>
          <label>Email <input name="email" type="email" autoComplete="email" required /></label>
          <label>Password <input name="password" type="password" minLength={10} maxLength={128} autoComplete={isNew ? 'new-password' : 'current-password'} required /></label>
          <button className="primary" disabled={busy}>{busy ? 'Please wait…' : isNew ? 'Create account' : 'Sign in'}</button>
        </form>
        <button className="flat" onClick={() => { setIsNew(!isNew); setFailure('') }}>
          {isNew ? 'Already have an account? Sign in' : 'New here? Create an account'}
        </button>
      </section>
    </main>
  )
}

export function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem('idea-validator-token') || '')
  const [page, setPage] = useState<Page>('validate')
  const [profile, setProfile] = useState<Profile>()
  const [runId, setRunId] = useState('')
  const [busy, setBusy] = useState(false)
  const [failure, setFailure] = useState('')
  const [notice, setNotice] = useState('')
  const [ideas, setIdeas] = useState<IdeaSummary[]>([])
  const [cursor, setCursor] = useState<string | null>(null)
  const [versions, setVersions] = useState<IdeaVersion[]>([])
  const [historyId, setHistoryId] = useState('')
  const [comparison, setComparison] = useState<Comparison>()
  const [selectedCard, setSelectedCard] = useState<Card>()
  const [challenging, setChallenging] = useState<Dimension>()
  const { run, events, problem } = useRun(runId, token)
  const card = selectedCard || (run?.result && 'verdict' in run.result ? run.result : undefined)
  const discovered = run?.result && 'ideas' in run.result ? run.result : undefined

  useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    void request<Profile>('/profile', { token, signal: controller.signal }).then(setProfile).catch((error) => {
      if (controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 404) setPage('profile')
      else if (error instanceof ApiError && error.status === 401) {
        sessionStorage.removeItem('idea-validator-token')
        setToken('')
      } else setFailure(message(error))
    })
    return () => controller.abort()
  }, [token])

  useEffect(() => {
    if (page !== 'history' || !token) return
    const controller = new AbortController()
    void request<{ items: IdeaSummary[]; next: string | null }>('/ideas', { token, signal: controller.signal })
      .then((history) => { setIdeas(history.items); setCursor(history.next) })
      .catch((error) => { if (!controller.signal.aborted) setFailure(message(error)) })
    return () => controller.abort()
  }, [page, token])

  async function perform(work: () => Promise<void>) {
    setBusy(true)
    setFailure('')
    setNotice('')
    try {
      await work()
    } catch (error) {
      setFailure(message(error))
    } finally {
      setBusy(false)
    }
  }

  function launch(path: string, body: unknown) {
    void perform(async () => {
      const started = await request<{ run_id: string }>(path, { token, method: 'POST', body })
      setSelectedCard(undefined)
      setChallenging(undefined)
      setRunId(started.run_id)
    })
  }

  function go(next: Page) {
    setFailure('')
    setNotice('')
    setPage(next)
  }

  function signOut() {
    sessionStorage.removeItem('idea-validator-token')
    setToken('')
    setProfile(undefined)
    setRunId('')
    setSelectedCard(undefined)
    setChallenging(undefined)
    setIdeas([])
    setVersions([])
    setHistoryId('')
    setComparison(undefined)
  }

  if (!token) return <Account onAuth={(value, isNew) => {
    sessionStorage.setItem('idea-validator-token', value)
    setToken(value)
    go(isNew ? 'profile' : 'validate')
  }} />

  return (
    <>
      <header className="site-header">
        <div className="header-inner">
          <span className="brand"><span aria-hidden="true" /> Idea Validator</span>
          <nav aria-label="Main navigation">{pages.map((item) => (
            <button key={item} className="nav-button" aria-current={page === item ? 'page' : undefined} onClick={() => go(item)}>{label(item)}</button>
          ))}</nav>
          <button className="flat" onClick={signOut}>Sign out</button>
        </div>
      </header>
      <main className="workspace">
        <h1>{({ validate: 'Validate an idea', discover: 'Discover ideas', profile: 'Your profile', history: 'Idea history' })[page]}</h1>
        {(failure || problem) && <p className="error" role="alert">{failure || problem}</p>}
        {notice && <p className="notice" role="status">{notice}</p>}

        {page === 'profile' && <section className="panel narrow">
          <ProfileForm key={profile?.profile_version ?? 0} profile={profile} busy={busy} onSave={(body) => {
            void perform(async () => {
              setProfile(await request<Profile>('/profile', { token, method: 'PUT', body }))
              setNotice('Profile saved.')
            })
          }} />
        </section>}

        {(page === 'validate' || page === 'discover') && <div className="work-grid">
          <div className="stack">
            <form className="panel stack" key={page} onSubmit={(event) => {
              event.preventDefault()
              const data = new FormData(event.currentTarget)
              if (page === 'validate') {
                const title = String(data.get('title') || '').trim()
                launch('/validate', { idea_text: data.get('idea'), ...(title ? { title } : {}) })
              } else {
                const niche = String(data.get('niche') || '').trim()
                launch('/discover', { max_ideas: Number(data.get('max')), ...(niche ? { niche } : {}) })
              }
            }}>
              {page === 'validate' ? <>
                <label>Title (optional) <input name="title" maxLength={200} placeholder="Offline study planner" /></label>
                <label>Your idea <textarea name="idea" minLength={20} maxLength={4000} rows={6} placeholder="What will you build, and who is it for?" required /></label>
              </> : <>
                <label>Niche (optional) <input name="niche" maxLength={80} placeholder="Education technology" /></label>
                <label>Maximum ideas <input name="max" type="number" min="1" max="10" required defaultValue="5" /></label>
              </>}
              {!profile && <p className="notice">Save your profile to start a run. <button type="button" onClick={() => go('profile')}>Open profile</button></p>}
              <button className="primary" disabled={busy || !profile}>{page === 'validate' ? 'Validate idea' : 'Discover ideas'}</button>
            </form>
            {run?.pending_question && <form className="panel stack" onSubmit={(event) => {
              event.preventDefault()
              const answer = new FormData(event.currentTarget).get('answer')
              void perform(async () => {
                await request(`/runs/${runId}/answer`, { token, method: 'POST', body: { question_id: run.pending_question?.question_id, answer } })
              })
            }}>
              <h2>{run.pending_question.text}</h2><p>{run.pending_question.why_it_changes_result}</p>
              <label>Your answer <textarea name="answer" rows={3} maxLength={4000} required /></label>
              <button className="primary" disabled={busy}>Send answer</button>
            </form>}
            {run?.pending_approval && <ApprovalModal approval={run.pending_approval} busy={busy} onDecision={(decision) => {
              void perform(async () => {
                await request(`/runs/${runId}/approve`, {
                  token, method: 'POST', body: { approval_id: run.pending_approval?.approval_id, decision },
                })
              })
            }} />}
            {discovered && <section className="panel stack"><h2>Suggested ideas</h2>
              {!discovered.ideas.length && <p>{discovered.reason || 'No ideas passed this run’s checks.'}</p>}
              <ul className="result-list">{discovered.ideas.map((idea) => <li key={idea.idea_id}>
                <div><strong>{idea.title}</strong><span>{idea.text}</span></div>
                <button onClick={() => setSelectedCard(idea.card)}>View verdict</button>
              </li>)}</ul>
            </section>}
          </div>
          <aside className="stack">
            {runId && <RunProgress run={run} events={events} />}
            {!runId && profile && <section className="panel stack"><h2>Your constraints</h2>
              <dl className="data-grid">
                <div><dt>Available hours</dt><dd>{profile.hours_per_week * profile.weeks_available * profile.team_size}</dd></div>
                <div><dt>Goal</dt><dd>{label(profile.goal)}</dd></div>
              </dl>
              <button onClick={() => go('profile')}>Edit profile</button>
            </section>}
          </aside>
          {card && <div className="full-width stack">
            <VerdictCard card={card} cacheHit={run?.cache_hit} onChallenge={setChallenging} />
            {challenging && <form className="panel stack" onSubmit={(event) => {
              event.preventDefault()
              const text = new FormData(event.currentTarget).get('objection')
              void perform(async () => {
                const result = await request<{ outcome: string; reason: string; verdict?: Card }>(`/ideas/${card.idea_id}/challenge`, {
                  token, method: 'POST', body: { claim_id: `score:${challenging}`, dimension: challenging, text },
                })
                if (result.verdict) setSelectedCard(result.verdict)
                setNotice(`${label(result.outcome)}. ${result.reason}`)
                setChallenging(undefined)
              })
            }}><h2>Challenge {label(challenging).toLowerCase()}</h2>
              <label>What should be reconsidered? <textarea name="objection" rows={3} maxLength={4000} required /></label>
              <div className="actions"><button type="button" onClick={() => setChallenging(undefined)}>Cancel</button><button className="primary" disabled={busy}>Submit challenge</button></div>
            </form>}
            {card.what_would_make_go.length > 0 && <div className="panel"><WhatIfList choices={card.what_would_make_go} busy={busy}
              onApply={(index, dimension, score) => launch(`/ideas/${card.idea_id}/whatif`, { change_index: index, apply: { dimension, new_score: score } })} /></div>}
          </div>}
        </div>}

        {page === 'history' && <div className="work-grid">
          <section className="panel stack"><h2>Saved ideas</h2>
            {ideas.length === 0 && <p>No ideas saved yet.</p>}
            <ul className="result-list">{ideas.map((idea) => <li key={idea.idea_id}>
              <div><strong>{idea.title}</strong><span>{idea.verdict ? label(idea.verdict) : 'Awaiting a verdict'} · Version {idea.latest_version}</span></div>
              <button disabled={busy} onClick={() => void perform(async () => {
                const result = await request<{ versions: IdeaVersion[] }>(`/ideas/${idea.idea_id}/versions`, { token })
                setVersions(result.versions)
                setHistoryId(idea.idea_id)
              })}>Versions</button>
            </li>)}</ul>
            {cursor && <button disabled={busy} onClick={() => void perform(async () => {
              const more = await request<{ items: IdeaSummary[]; next: string | null }>(`/ideas?cursor=${encodeURIComponent(cursor)}`, { token })
              setIdeas((existing) => [...existing, ...more.items])
              setCursor(more.next)
            })}>Load more</button>}
            {!!versions.length && <><h3>{ideas.find((idea) => idea.idea_id === historyId)?.title} versions</h3>
              <ul className="result-list">{versions.map((version) => <li key={version.version}>
                <div><strong>Version {version.version}</strong><span>{new Date(version.created_at).toLocaleDateString()}</span></div>
                <span>{version.verdict ? label(version.verdict) : 'Pending'}{version.score !== null ? ` · ${version.score}/100` : ''}</span>
              </li>)}</ul>
            </>}
          </section>
          <section className="panel stack"><h2>Compare ideas</h2>
            <form className="stack" onSubmit={(event) => {
              event.preventDefault()
              const data = new FormData(event.currentTarget)
              void perform(async () => {
                const query = new URLSearchParams({ a: String(data.get('a')), b: String(data.get('b')) })
                setComparison(await request<Comparison>(`/compare?${query}`, { token }))
              })
            }}>
              {['a', 'b'].map((key, index) => <label key={key}>Idea {index + 1}<select name={key} required defaultValue="">
                <option value="" disabled>Select an idea</option>
                {ideas.filter((idea) => idea.verdict).map((idea) => <option value={idea.idea_id} key={idea.idea_id}>{idea.title}</option>)}
              </select></label>)}
              <button className="primary" disabled={busy || !ideas.some((idea) => idea.verdict)}>Compare</button>
            </form>
            {comparison && <table><thead><tr><th>Dimension</th><th>Idea 1 · {label(comparison.a_verdict)}</th><th>Idea 2 · {label(comparison.b_verdict)}</th></tr></thead>
              <tbody>{comparison.dimensions.map(({ dimension, a, b }) => <tr key={dimension}>
                <th>{label(dimension)}</th><td>{a.score ?? '—'}<small>{Math.round(a.confidence * 100)}% confidence</small></td>
                <td>{b.score ?? '—'}<small>{Math.round(b.confidence * 100)}% confidence</small></td>
              </tr>)}</tbody>
            </table>}
          </section>
        </div>}
      </main>
    </>
  )
}
