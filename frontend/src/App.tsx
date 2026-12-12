import { useCallback, useEffect, useRef, useState } from 'react'
import ChatMessageView from './components/ChatMessage'
import Composer from './components/Composer'
import GraphPanel from './components/GraphPanel'
import type { GraphMessage } from './components/GraphPanel'
import StatusStrip from './components/StatusStrip'
import Welcome from './components/Welcome'
import { ChatIcon, GraphIcon } from './components/icons'
import { askStream, fetchNeo4jConfig, fetchStatus } from './lib/api'
import type {
  AskResult,
  AssistantMessage,
  ChatMessage,
  ModelProvider,
  Neo4jConfig,
  ProcessStep,
  SystemStatus,
} from './lib/types'

let messageSequence = 0

function nextMessageId(): string {
  messageSequence += 1
  return `m${messageSequence}`
}

function App() {
  const [status, setStatus] = useState<SystemStatus | null>(null)
  const [statusError, setStatusError] = useState(false)
  const [statusRefreshing, setStatusRefreshing] = useState(false)
  const [neo4jConfig, setNeo4jConfig] = useState<Neo4jConfig | null>()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [composerVersion, setComposerVersion] = useState(0)
  const [provider, setProvider] = useState<ModelProvider>('groq')
  const [busy, setBusy] = useState(false)
  const [view, setView] = useState<'chat' | 'graph'>('chat')
  const [activeGraphId, setActiveGraphId] = useState<string | null>(null)

  const scrollRef = useRef<HTMLDivElement>(null)
  const busyRef = useRef(false)
  const scrollTargetRef = useRef<string | null>(null)
  const statusRequestRef = useRef<AbortController | null>(null)

  const loadStatus = useCallback((force = false) => {
    if (statusRequestRef.current && !force) return
    statusRequestRef.current?.abort()
    const request = new AbortController()
    statusRequestRef.current = request

    fetchStatus(force, request.signal)
      .then((data) => {
        if (request.signal.aborted) return
        setStatus(data)
        setStatusError(false)
      })
      .catch(() => {
        if (request.signal.aborted) return
        setStatus(null)
        setStatusError(true)
      })
      .finally(() => {
        if (request.signal.aborted) return
        statusRequestRef.current = null
        if (force) setStatusRefreshing(false)
      })
  }, [])

  useEffect(() => {
    let alive = true

    fetchNeo4jConfig().then((config) => {
      if (alive) setNeo4jConfig(config)
    })

    loadStatus()
    const timer = window.setInterval(() => loadStatus(), 30000)

    return () => {
      alive = false
      statusRequestRef.current?.abort()
      statusRequestRef.current = null
      window.clearInterval(timer)
    }
  }, [loadStatus])

  const refreshStatus = () => {
    setStatusRefreshing(true)
    loadStatus(true)
  }

  const retryGraphConnection = () => {
    setNeo4jConfig(undefined)
    void fetchNeo4jConfig().then(setNeo4jConfig)
  }

  useEffect(() => {
    const scroll = scrollRef.current
    if (!scroll) return

    if (messages.length === 0) {
      scroll.scrollTop = 0
      return
    }

    const targetId = scrollTargetRef.current
    if (targetId) {
      scrollTargetRef.current = null
      const target = document.getElementById(`msg-${targetId}`)
      if (target) {
        const inset = Number.parseFloat(getComputedStyle(scroll).scrollPaddingTop) || 0
        const top =
          scroll.scrollTop + target.getBoundingClientRect().top - scroll.getBoundingClientRect().top - inset
        const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
        scroll.scrollTo({ top, behavior: reduceMotion ? 'auto' : 'smooth' })
        return
      }
    }

    const last = messages[messages.length - 1]
    if (last.kind === 'assistant' && last.status === 'streaming') {
      scroll.scrollTop = scroll.scrollHeight
    }
  }, [messages])

  const updateAssistant = useCallback(
    (id: string, updater: (message: AssistantMessage) => AssistantMessage) => {
      setMessages((previous) =>
        previous.map((message) =>
          message.kind === 'assistant' && message.id === id ? updater(message) : message,
        ),
      )
    },
    [],
  )

  const send = useCallback(
    async (rawQuestion: string) => {
      const question = rawQuestion.trim()
      if (!question || busyRef.current) return

      busyRef.current = true
      setBusy(true)
      setView('chat')

      const userId = nextMessageId()
      const assistantId = nextMessageId()
      scrollTargetRef.current = userId

      setMessages((previous) => [
        ...previous,
        { kind: 'user', id: userId, text: question },
        {
          kind: 'assistant',
          id: assistantId,
          status: 'streaming',
          steps: [],
          activeLabel: 'Memproses pertanyaan...',
        },
      ])

      try {
        await askStream(question, provider, {
          onStep: (step) => {
            updateAssistant(assistantId, (message) => {
              const steps = [...message.steps]
              const index = steps.findIndex((item) => item.id === step.id)
              const nextStep: ProcessStep = {
                id: step.id,
                label: step.label,
                state: step.state,
              }

              if (index >= 0) steps[index] = nextStep
              else steps.push(nextStep)

              return {
                ...message,
                steps,
                activeLabel:
                  step.state === 'active' ? `${step.label}...` : message.activeLabel,
              }
            })
          },
          onResult: (data: AskResult) => {
            scrollTargetRef.current = assistantId
            updateAssistant(assistantId, (message) => ({
              ...message,
              status: 'done',
              result: data,
            }))
            if (data.visual_cypher || data.cypher) setActiveGraphId(assistantId)
          },
          onError: (error) => {
            updateAssistant(assistantId, (message) => ({
              ...message,
              status: 'error',
              error,
            }))
          },
        })

        updateAssistant(assistantId, (message) =>
          message.status === 'streaming'
            ? { ...message, status: 'error', error: 'Tidak menerima hasil dari server.' }
            : message,
        )
      } catch (error) {
        const detail = error instanceof Error ? error.message : String(error)
        updateAssistant(assistantId, (message) => ({
          ...message,
          status: 'error',
          error: `Gagal menghubungi server: ${detail}`,
        }))
      } finally {
        busyRef.current = false
        setBusy(false)
      }
    },
    [provider, updateAssistant],
  )

  const newChat = useCallback(() => {
    if (busyRef.current) return
    scrollTargetRef.current = null
    setMessages([])
    setActiveGraphId(null)
    setView('chat')
  }, [])

  const showGraph = useCallback((id: string) => {
    setActiveGraphId(id)
    setView('graph')
  }, [])

  const graphMessages = messages.filter(
    (message): message is GraphMessage =>
      message.kind === 'assistant' && Boolean(message.result?.visual_cypher || message.result?.cypher),
  )
  const activeGraph =
    graphMessages.find((message) => message.id === activeGraphId) ??
    graphMessages[graphMessages.length - 1] ??
    null

  return (
    <div className="app" data-view={view}>
      <div className="workspace">
        <div className="backdrop" aria-hidden="true">
          <div className="backdrop-grid" />
        </div>

        <GraphPanel
          message={activeGraph}
          config={neo4jConfig}
          status={status}
          onReconnect={retryGraphConnection}
        />

        <StatusStrip
          status={status}
          provider={provider}
          statusError={statusError}
          refreshing={statusRefreshing}
          onRefresh={refreshStatus}
        />

        <div className="chat-card">
          <div className="chat-surface">
            <div className="chat-scroll" ref={scrollRef} tabIndex={0} role="region" aria-label="Isi percakapan">
              <div className="chat-inner">
                {messages.length === 0 ? (
                  <Welcome
                    onSelect={(question) => {
                      setComposerVersion((version) => version + 1)
                      void send(question)
                    }}
                  />
                ) : (
                  messages.map((message) => (
                    <ChatMessageView
                      key={message.id}
                      message={message}
                      graphActive={message.kind === 'assistant' && activeGraph?.id === message.id}
                      onShowGraph={showGraph}
                    />
                  ))
                )}
              </div>
            </div>

            <Composer
              key={composerVersion}
              busy={busy}
              provider={provider}
              models={status?.models}
              onProviderChange={setProvider}
              onSubmit={send}
              onNewChat={newChat}
            />
          </div>
        </div>
      </div>

      <button
        type="button"
        className="mobile-view-toggle"
        onClick={() => setView((current) => (current === 'chat' ? 'graph' : 'chat'))}
        title={view === 'chat' ? 'Lihat visualisasi graf' : 'Kembali ke percakapan'}
        aria-label={view === 'chat' ? 'Lihat visualisasi graf' : 'Kembali ke percakapan'}
      >
        {view === 'chat' ? <GraphIcon /> : <ChatIcon />}
        <span>{view === 'chat' ? 'Graf' : 'Chat'}</span>
      </button>
    </div>
  )
}

export default App
