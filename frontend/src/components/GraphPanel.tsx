import { useEffect, useRef, useState } from 'react'
import { markGraphChanged } from '../lib/glass'
import { mountGraph, NODE_PALETTE } from '../lib/neovis'
import type { GraphHandle, GraphStats, InspectPayload } from '../lib/neovis'
import type { AssistantMessage, Neo4jConfig, SystemStatus } from '../lib/types'
import {
  CloseIcon,
  ExpandIcon,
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
const WELCOME_GRAPH_CYPHER = `
MATCH (j:Jadwal)-[bagian:BAGIAN_DARI]->(m:Matakuliah),
      (j)-[untuk:UNTUK_KELAS]->(k:Kelas),
      (j)-[di:BERLANGSUNG_DI]->(r:Ruangan),
      (d:Dosen)-[ampu:MENGAMPU]->(j)
RETURN j, bagian, m, untuk, k, di, r, d, ampu
ORDER BY j.jadwal_id, d.dosen_id
LIMIT 1
`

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
  cypher,
  preview,
  config,
  activeLabel,
  onReconnect,
}: {
  cypher: string
  preview: boolean
  config: Neo4jConfig | null | undefined
  activeLabel: string | null
  onReconnect: () => void
}) {
  const handleRef = useRef<GraphHandle | null>(null)
  const [stats, setStats] = useState<GraphStats | null>(null)
  const [failed, setFailed] = useState(false)
  const [inspect, setInspect] = useState<InspectPayload | null>(null)
  const [frozen, setFrozen] = useState(false)
  const [attempt, setAttempt] = useState(0)

  const neoVisMissing = !window.NeoVis
  const unavailable = failed || neoVisMissing || config === null
  const empty = stats?.nodes === 0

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
    if (config === null) {
      onReconnect()
      return
    }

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

  const inspectColor = inspect ? (NODE_PALETTE[inspect.label] ?? '#64748b') : '#64748b'

  return (
    <div className="graph-view">
      <div id={CONTAINER_ID} className="graph-host" />

      <div
        className="graph-tools"
        role="toolbar"
        aria-label="Kontrol graf"
        hidden={!stats?.nodes || unavailable}
      >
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

      {!unavailable && !stats && (
        <div className="graph-loading" role="status">
          <span className="spinner" />
          {config ? 'Memuat data graf…' : 'Menyiapkan koneksi graf…'}
        </div>
      )}

      {(unavailable || (preview && empty)) && (
        <div className="graph-fail">
          <p>{unavailable ? 'Visualisasi gagal dimuat.' : 'Belum ada contoh jadwal.'}</p>
          <span>
            {neoVisMissing
              ? 'Muat ulang halaman untuk memuat NeoVis.'
              : config === null
                ? 'Periksa apakah backend aktif, lalu coba lagi.'
                : failed
                  ? 'Pastikan Neo4j aktif di port 7687, lalu coba lagi.'
                  : 'Graf contoh memerlukan jadwal yang terhubung ke mata kuliah, kelas, ruang, dan dosen.'}
          </span>
          {!neoVisMissing && (
            <button type="button" onClick={retry}>
              Coba lagi
            </button>
          )}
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

interface GraphPanelProps {
  message: GraphMessage | null
  config: Neo4jConfig | null | undefined
  status: SystemStatus | null
  onReconnect: () => void
}

export default function GraphPanel({ message, config, status, onReconnect }: GraphPanelProps) {
  const [activeLabel, setActiveLabel] = useState<string | null>(null)

  return (
    <aside className="canvas" aria-label="Visualisasi graf Neo4j">
      <div className="canvas-stage">
        <GraphView
          key={message?.id ?? 'welcome'}
          cypher={message ? message.result.visual_cypher || message.result.cypher : WELCOME_GRAPH_CYPHER}
          preview={!message}
          config={config}
          activeLabel={activeLabel}
          onReconnect={onReconnect}
        />
        {!message && (
          <footer className="graph-credits">
            <span>Basis Data Graf · Kelas 7A · Kelompok 5</span>
            <span>Achmad Izza Al-Islami · Ahmad Ridho · Sahrul Efendi</span>
          </footer>
        )}
      </div>

      <LegendRail
        status={status}
        activeLabel={activeLabel}
        interactive={Boolean(config)}
        onHoverLabel={setActiveLabel}
      />
    </aside>
  )
}
