import { useEffect, useRef, useState } from 'react'
import { markGraphChanged } from '../lib/glass'
import { mountGraph, NODE_PALETTE } from '../lib/neovis'
import type { GraphHandle, GraphStats, InspectPayload } from '../lib/neovis'
import type { AssistantMessage, Neo4jConfig, SystemStatus } from '../lib/types'
import {
  CloseIcon,
  ExpandIcon,
  GraphIcon,
  PauseIcon,
  PlayIcon,
  ZoomInIcon,
  ZoomOutIcon,
} from './icons'

export interface GraphMessage extends AssistantMessage {
  result: NonNullable<AssistantMessage['result']>
}

const LEGEND = [
  { key: 'Matakuliah', label: 'Matakuliah', color: 'var(--node-matakuliah)' },
  { key: 'Dosen', label: 'Dosen', color: 'var(--node-dosen)' },
  { key: 'Kelas', label: 'Kelas', color: 'var(--node-kelas)' },
  { key: 'Ruangan', label: 'Ruangan', color: 'var(--node-ruangan)' },
  { key: 'Jadwal', label: 'Jadwal', color: 'var(--node-jadwal)' },
  { key: 'CPL', label: 'CPL', color: 'var(--node-cpl)' },
  { key: 'CPMK', label: 'CPMK', color: 'var(--node-cpmk)' },
  { key: 'Pertemuan', label: 'Pertemuan', color: 'var(--node-pertemuan)' },
  { key: 'Pustaka', label: 'Pustaka', color: 'var(--node-pustaka)' },
]

const CONTAINER_ID = 'neovis-canvas'

interface LegendRailProps {
  status: SystemStatus | null
  activeLabel: string | null
  interactive: boolean
  onHoverLabel: (label: string | null) => void
}

function LegendRail({ status, activeLabel, interactive, onHoverLabel }: LegendRailProps) {
  const neoOk = Boolean(status?.neo4j_ready)
  const counts = status?.label_counts ?? {}

  return (
    <div className="legend-rail" role="list" aria-label="Legenda simpul">
      {LEGEND.map((item) => {
        const count = neoOk ? (counts[item.key] ?? 0) : '—'
        const isActive = activeLabel === item.key

        return (
          <div
            className={`legend-item ${isActive ? 'is-active' : ''}`}
            key={item.key}
            role="listitem"
            title={`${item.label}: ${count}`}
            onMouseEnter={() => interactive && onHoverLabel(item.key)}
            onMouseLeave={() => interactive && onHoverLabel(null)}
          >
            <span className="legend-dot" style={{ background: item.color }} />
            <span className="legend-name">{item.label}</span>
            <span className="legend-count">{count}</span>
          </div>
        )
      })}
    </div>
  )
}

function GraphView({
  message,
  config,
  activeLabel,
}: {
  message: GraphMessage
  config: Neo4jConfig | null
  activeLabel: string | null
}) {
  const handleRef = useRef<GraphHandle | null>(null)
  const [stats, setStats] = useState<GraphStats | null>(null)
  const [failed, setFailed] = useState(false)
  const [inspect, setInspect] = useState<InspectPayload | null>(null)
  const [frozen, setFrozen] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const cypher = message.result.visual_cypher || message.result.cypher
  const neoVisMissing = !window.NeoVis

  useEffect(() => {
    if (!config) return

    const host = document.getElementById(CONTAINER_ID)
    const handle = mountGraph({
      containerId: CONTAINER_ID,
      cypher,
      config,
      onStats: setStats,
      onError: () => setFailed(true),
      onInspect: setInspect,
      onDraw: () => markGraphChanged(document.getElementById(CONTAINER_ID)),
    })

    handleRef.current = handle

    if (!handle) {
      const timer = window.setTimeout(() => setFailed(true), 0)
      return () => window.clearTimeout(timer)
    }

    let resizeTimer: number | undefined
    const observer = new ResizeObserver(() => {
      window.clearTimeout(resizeTimer)
      resizeTimer = window.setTimeout(() => handleRef.current?.redraw(), 80)
    })
    if (host) observer.observe(host)

    return () => {
      observer.disconnect()
      window.clearTimeout(resizeTimer)
      handle.destroy()
      handleRef.current = null
    }
  }, [cypher, config, attempt])

  useEffect(() => {
    if (stats) {
      handleRef.current?.highlightLabel(activeLabel)
    }
  }, [activeLabel, stats])

  const retry = () => {
    setFailed(false)
    setStats(null)
    setInspect(null)
    setFrozen(false)
    setAttempt((value) => value + 1)
  }

  const togglePhysics = () => {
    if (frozen) {
      handleRef.current?.resume()
      setFrozen(false)
    } else {
      handleRef.current?.freeze()
      setFrozen(true)
    }
  }

  const meta =
    failed || neoVisMissing
      ? 'Gagal memuat'
      : stats
        ? `${stats.nodes} simpul · ${stats.edges} relasi`
        : 'Merender graf...'

  const inspectColor = inspect ? (NODE_PALETTE[inspect.label] ?? '#64748b') : '#64748b'

  return (
    <div className="graph-view">
      <div id={CONTAINER_ID} className="graph-host" />

      <div className="graph-top">
        <div className="graph-pill">
          <GraphIcon />
          <strong>Sub-graf</strong>
          <span className="graph-stat">{meta}</span>
        </div>

        <div className="graph-tools" role="toolbar" aria-label="Kontrol graf">
          <button
            type="button"
            title="Perbesar"
            aria-label="Perbesar"
            onClick={() => handleRef.current?.zoomIn()}
          >
            <ZoomInIcon />
          </button>
          <button
            type="button"
            title="Perkecil"
            aria-label="Perkecil"
            onClick={() => handleRef.current?.zoomOut()}
          >
            <ZoomOutIcon />
          </button>
          <button
            type="button"
            title="Pas layar"
            aria-label="Pas layar"
            onClick={() => handleRef.current?.fit()}
          >
            <ExpandIcon />
          </button>
          <span className="tool-sep" />
          <button
            type="button"
            className={frozen ? 'is-active' : ''}
            title={frozen ? 'Lanjutkan simulasi' : 'Bekukan tata letak'}
            aria-label={frozen ? 'Lanjutkan simulasi' : 'Bekukan tata letak'}
            aria-pressed={frozen}
            onClick={togglePhysics}
          >
            {frozen ? <PlayIcon /> : <PauseIcon />}
          </button>
        </div>
      </div>

      {!config && (
        <div className="graph-loading">
          <span className="spinner" />
          Menyiapkan koneksi graf...
        </div>
      )}

      {(failed || neoVisMissing) && (
        <div className="graph-fail">
          <p>Visualisasi gagal dimuat.</p>
          <span>Pastikan Neo4j aktif di port 7687, lalu coba lagi.</span>
          <button type="button" onClick={retry}>
            Coba lagi
          </button>
        </div>
      )}

      {inspect && (
        <div className="inspect-card">
          <div className="inspect-head">
            <span className="inspect-dot" style={{ background: inspectColor }} />
            <span className="inspect-label">{inspect.label}</span>
            <button type="button" onClick={() => setInspect(null)} aria-label="Tutup properti">
              <CloseIcon />
            </button>
          </div>
          <div className="inspect-fields">
            {inspect.fields.map((field) => (
              <span className="inspect-field" key={field.name}>
                <span>{field.name}</span>
                <strong>{field.value}</strong>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function CanvasEmpty({ status, statusError }: { status: SystemStatus | null; statusError: boolean }) {
  const offline = statusError
  const neoDown = !offline && status !== null && !status.neo4j_ready

  return (
    <div className="canvas-empty">
      <div className="canvas-empty-icon">
        <GraphIcon />
      </div>
      <h2>Kanvas visualisasi</h2>
      <p>Ajukan pertanyaan, lalu sub-graf Neo4j akan dirender di sini.</p>

      {offline && <span className="canvas-note bad">Backend tidak terjangkau.</span>}
      {neoDown && (
        <span className="canvas-note warn">
          Neo4j belum terhubung — periksa service pada port 7687.
        </span>
      )}

      <div className="canvas-empty-meta">
        <span>Basis Data Graf</span>
        <span className="dot-sep" />
        <span>Kelas 7A · Kelompok 5</span>
      </div>
      <p className="canvas-empty-members">
        Achmad Izza Al-Islami · Ahmad Ridho · Sahrul Efendi
      </p>
    </div>
  )
}

interface GraphPanelProps {
  message: GraphMessage | null
  config: Neo4jConfig | null
  status: SystemStatus | null
  statusError: boolean
}

export default function GraphPanel({ message, config, status, statusError }: GraphPanelProps) {
  const [activeLabel, setActiveLabel] = useState<string | null>(null)

  return (
    <aside className="canvas" aria-label="Visualisasi graf Neo4j">
      <div className="canvas-stage">
        {message ? (
          <GraphView key={message.id} message={message} config={config} activeLabel={activeLabel} />
        ) : (
          <CanvasEmpty status={status} statusError={statusError} />
        )}
      </div>

      <LegendRail
        status={status}
        activeLabel={activeLabel}
        interactive={Boolean(message)}
        onHoverLabel={setActiveLabel}
      />
    </aside>
  )
}
