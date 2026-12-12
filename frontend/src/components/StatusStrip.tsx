import type { SystemStatus } from '../lib/types'
import { BoltIcon, DatabaseIcon, LayersIcon, RefreshIcon } from './icons'

interface StatusStripProps {
  status: SystemStatus | null
  statusError: boolean
  refreshing?: boolean
  onRefresh?: () => void
}

type Tone = 'ok' | 'bad' | 'warn' | 'idle'

export default function StatusStrip({
  status,
  statusError,
  refreshing = false,
  onRefresh,
}: StatusStripProps) {
  const vectorState = status?.vector?.state
  const vectorOk = vectorState === 'ONLINE'

  const cells: Array<{
    key: string
    icon: typeof DatabaseIcon
    label: string
    value: string
    tone: Tone
    hint: string
  }> = [
    {
      key: 'neo4j',
      icon: DatabaseIcon,
      label: 'Neo4j',
      value: statusError ? 'Offline' : status ? (status.neo4j_ready ? 'Siap' : 'Down') : '—',
      tone: statusError ? 'bad' : status ? (status.neo4j_ready ? 'ok' : 'bad') : 'idle',
      hint: status?.neo4j_error || (status?.db ? `Database: ${status.db}` : 'Status graf Neo4j'),
    },
    {
      key: 'groq',
      icon: BoltIcon,
      label: 'Groq',
      value: statusError ? 'Offline' : status ? (status.groq_ready ? 'Siap' : 'Down') : '—',
      tone: statusError ? 'bad' : status ? (status.groq_ready ? 'ok' : 'bad') : 'idle',
      hint: status?.groq_error || (status?.model ? `Model: ${status.model}` : 'Status LLM Groq'),
    },
    {
      key: 'vector',
      icon: LayersIcon,
      label: 'Vector',
      value: statusError ? 'Offline' : vectorState ? (vectorOk ? 'Siap' : vectorState) : '—',
      tone: statusError ? 'bad' : vectorOk ? 'ok' : vectorState ? 'warn' : 'idle',
      hint:
        status?.vector?.error ||
        (status?.vector?.chunks !== undefined
          ? `${status.vector.chunks} potongan RPS`
          : 'Indeks pencarian semantik'),
    },
  ]

  return (
    <section className="status-strip" aria-label="Status sistem">
      <div className="status-cells">
        {cells.map((cell) => {
          const Icon = cell.icon
          return (
            <div className={`status-cell ${cell.tone}`} key={cell.key} title={cell.hint}>
              <span className="status-icon">
                <Icon />
              </span>
              <span className="status-meta">
                <span className="status-label">{cell.label}</span>
                <span className={`status-value ${cell.tone}`}>
                  <span className="status-dot" aria-hidden="true" />
                  <span className="status-text">{cell.value}</span>
                </span>
              </span>
            </div>
          )
        })}
      </div>

      {onRefresh && (
        <button
          type="button"
          className={`status-refresh ${refreshing ? 'is-spinning' : ''}`}
          onClick={onRefresh}
          disabled={refreshing}
          title="Muat ulang status sistem"
          aria-label="Muat ulang status sistem"
        >
          <RefreshIcon />
        </button>
      )}
    </section>
  )
}
