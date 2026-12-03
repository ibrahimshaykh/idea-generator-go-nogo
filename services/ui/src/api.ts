import type { RunEvent } from './types'

declare global {
  interface Window {
    __CONFIG__?: { apiBase?: string }
  }
}

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

export function apiBase(): string {
  const address = window.__CONFIG__?.apiBase || '/api'
  const resolved = new URL(address, window.location.origin)
  if (resolved.origin !== window.location.origin || resolved.username || resolved.password || resolved.hash || resolved.search) return '/api'
  return resolved.pathname.replace(/\/$/, '')
}

export async function request<T>(path: string, options: { token?: string; method?: string; body?: unknown; signal?: AbortSignal } = {}) {
  const headers = new Headers()
  if (options.token) headers.set('Authorization', `Bearer ${options.token}`)
  if (options.body !== undefined) headers.set('Content-Type', 'application/json')
  const response = await fetch(apiBase() + path, {
    method: options.method || 'GET',
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) throw new ApiError(response.status, data?.error?.message || 'The request could not be completed.')
  return data as T
}

export function parseEvent(frame: string): RunEvent | undefined {
  let id = 0
  let event = ''
  const data: string[] = []
  for (const line of frame.split('\n')) {
    if (line.startsWith('id:')) id = Number(line.slice(3).trim())
    if (line.startsWith('event:')) event = line.slice(6).trim()
    if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
  }
  if (!event || !Number.isSafeInteger(id) || id < 1 || !data.length) return
  try {
    return { id, event, data: JSON.parse(data.join('\n')) as Record<string, unknown> }
  } catch {
    return
  }
}

export async function runEvents(runId: string, token: string, last: number, signal: AbortSignal, receive: (event: RunEvent) => void) {
  const response = await fetch(`${apiBase()}/runs/${encodeURIComponent(runId)}/events`, {
    headers: { Authorization: `Bearer ${token}`, Accept: 'text/event-stream', 'Last-Event-ID': String(last) },
    signal,
  })
  if (!response.ok || !response.body) throw new ApiError(response.status, 'Could not connect to live progress.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) return
      buffer = (buffer + value).replace(/\r\n/g, '\n')
      const frames = buffer.split('\n\n')
      buffer = frames.pop() || ''
      for (const frame of frames) {
        const event = parseEvent(frame)
        if (event && event.id > last) {
          last = event.id
          receive(event)
        }
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
  }
}
