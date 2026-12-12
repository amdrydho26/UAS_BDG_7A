import type { AskResult, ModelProvider, Neo4jConfig, SystemStatus } from './types'

async function readError(response: Response): Promise<string> {
  try {
    const payload = (await response.json()) as { error?: unknown }
    if (typeof payload.error === 'string' && payload.error.trim()) {
      return payload.error
    }
  } catch {
    // The body is not JSON; fall back to the HTTP status below.
  }
  return `HTTP ${response.status}`
}

export async function fetchNeo4jConfig(): Promise<Neo4jConfig | null> {
  try {
    const response = await fetch('/api/neo4j-config')
    if (!response.ok) return null
    return (await response.json()) as Neo4jConfig
  } catch {
    return null
  }
}

export async function fetchStatus(force = false, signal?: AbortSignal): Promise<SystemStatus> {
  const response = await fetch(force ? '/api/status?refresh=1' : '/api/status', {
    cache: 'no-store',
    signal,
  })
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as SystemStatus
}

export interface StepEvent {
  id: number
  label: string
  state: 'active' | 'done'
}

type StreamEvent =
  | ({ type: 'step' } & StepEvent)
  | { type: 'result'; data: AskResult }
  | { type: 'error'; error: string }

export interface StreamHandlers {
  onStep: (step: StepEvent) => void
  onResult: (data: AskResult) => void
  onError: (message: string) => void
}

export async function askStream(
  question: string,
  provider: ModelProvider,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch('/api/ask_stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, provider }),
    signal,
  })

  if (!response.ok || !response.body) {
    handlers.onError(await readError(response))
    return
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  const dispatch = (line: string) => {
    const trimmed = line.trim()
    if (!trimmed) return

    let event: StreamEvent
    try {
      event = JSON.parse(trimmed) as StreamEvent
    } catch {
      return
    }

    if (event.type === 'step') {
      handlers.onStep({ id: event.id, label: event.label, state: event.state })
    } else if (event.type === 'result') {
      handlers.onResult(event.data)
    } else if (event.type === 'error') {
      handlers.onError(event.error)
    }
  }

  while (true) {
    const { value, done } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() ?? ''
    for (const line of lines) dispatch(line)
  }

  buffer += decoder.decode()
  dispatch(buffer)
}
