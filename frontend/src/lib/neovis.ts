import type { Neo4jConfig } from './types'

export const NODE_PALETTE: Record<string, string> = {
  Matakuliah: '#8ab4f8',
  Dosen: '#81c995',
  Kelas: '#fdd663',
  Ruangan: '#c58af9',
  Jadwal: '#9aa0a6',
  CPL: '#f28b82',
  CPMK: '#78d9ec',
  Pertemuan: '#7dd3c7',
  Pustaka: '#ffb86b',
  Kurikulum: '#b2a3f3',
  SemesterKurikulum: '#97c9fa',
  SlotPilihan: '#ffc780',
}

const SHAPE_PALETTE: Record<string, string> = {
  Matakuliah: 'dot',
  Dosen: 'dot',
  Kelas: 'square',
  Ruangan: 'diamond',
  Jadwal: 'dot',
  CPL: 'hexagon',
  CPMK: 'dot',
  Pertemuan: 'square',
  Pustaka: 'triangle',
}

interface RawNode {
  labels?: string[]
  properties?: Record<string, unknown>
  type?: string
}

interface RawEdge extends RawNode {
  startNode?: unknown
  start?: unknown
  endNode?: unknown
  end?: unknown
}

interface GraphNode {
  id: string | number
  label?: string
  raw?: RawNode
  from?: string | number
  to?: string | number
  [key: string]: unknown
}

interface GraphEdge {
  id: string | number
  label?: string
  raw?: RawEdge
  from?: string | number
  to?: string | number
  [key: string]: unknown
}

interface GraphCollection<T> {
  length: number
  get(): T[]
  update(data: unknown): void
}

type SafeEdgeCollection = GraphCollection<GraphEdge> & {
  _hasSafetyWrapper?: boolean
}

interface GraphPoint {
  x: number
  y: number
}

interface GraphNetwork {
  on(
    event: string,
    callback: (params: { nodes?: Array<string | number> }) => void,
  ): void
  once(event: 'stabilizationIterationsDone', callback: () => void): void
  fit(options?: Record<string, unknown>): void
  getBoundingBox(nodeId: GraphNode['id']):
    | { left: number; right: number; top: number; bottom: number }
    | undefined
  getScale?(): number
  moveTo?(options: {
    position?: GraphPoint
    offset?: GraphPoint
    scale?: number
    animation?: false | Record<string, unknown>
  }): void
  selectNodes?(nodeIds: Array<string | number>): void
  unselectAll?(): void
  setOptions(options: Record<string, unknown>): void
  redraw?(): void
  destroy?(): void
}

interface NeoVisInstance {
  nodes?: GraphCollection<GraphNode>
  edges?: SafeEdgeCollection
  network?: GraphNetwork
  renderWithCypher(cypher: string): void
  registerOnEvent(event: string, callback: (payload?: unknown) => void): void
}

export interface GraphStats {
  nodes: number
  edges: number
}

export interface InspectField {
  name: string
  value: string
}

export interface InspectPayload {
  label: string
  fields: InspectField[]
}

export interface GraphHandle {
  fit(): void
  zoomIn(): void
  zoomOut(): void
  freeze(): void
  resume(): void
  highlightLabel(label: string | null): void
  redraw(): void
  destroy(): void
}

interface MountOptions {
  containerId: string
  cypher: string
  config: Neo4jConfig
  onStats: (stats: GraphStats) => void
  onError: () => void
  onInspect: (payload: InspectPayload | null) => void
  onDraw?: () => void
}

function readNode(node: GraphNode): RawNode {
  return node.raw ?? (node as unknown as RawNode)
}

function buildInspection(node: GraphNode): InspectPayload {
  const raw = readNode(node)
  const props = raw.properties ?? {}
  const label = raw.labels?.[0] ?? 'Node'
  const fields: InspectField[] = []

  const text = (value: unknown) =>
    value === undefined || value === null || value === '' ? '-' : String(value)
  const add = (name: string, value: unknown) => fields.push({ name, value: text(value) })

  switch (label) {
    case 'Matakuliah':
      add('Nama', props.nama_mk)
      add('Kode', props.kode_mk)
      add('SKS', props.total_sks)
      add('Jenis', props.jenis_mk)
      add('Smt', props.semester)
      if (props.kode_kurikulum) add('Kode kurikulum', props.kode_kurikulum)
      if (props.kategori_kurikulum) add('Kategori kurikulum', props.kategori_kurikulum)
      if (props.catatan_kurikulum) add('Catatan kurikulum', props.catatan_kurikulum)
      break
    case 'Dosen':
      add('Nama', props.nama_dosen)
      add('ID', props.dosen_id)
      break
    case 'Ruangan':
      add('Ruang', props.kode_ruangan)
      add('Gedung', props.gedung)
      add('Kategori', props.kategori)
      break
    case 'Jadwal':
      add('ID', props.jadwal_id)
      add('Waktu', `${text(props.hari)} ${text(props.jam_mulai)}-${text(props.jam_selesai)}`)
      add('Tipe', props.tipe_pertemuan)
      break
    case 'Kelas':
      add('Nama', `Kelas ${text(props.nama_kelas)}`)
      add('Semester', props.semester)
      break
    case 'CPL':
      add('Kode', props.kode_cpl)
      add('Deskripsi', props.deskripsi)
      break
    case 'CPMK':
      add('Kode', props.kode_cpmk)
      add('Deskripsi', props.deskripsi)
      break
    case 'Pertemuan':
      add('Minggu', props.minggu_ke)
      add('Materi', props.materi)
      break
    case 'Pustaka':
      add('Referensi', props.referensi ?? props.name)
      break
    case 'Kurikulum':
      add('Nama', props.name)
      add('Total SKS', props.total_sks)
      add('Sumber', props.sumber)
      break
    case 'SemesterKurikulum':
    case 'SlotPilihan':
      add('Kurikulum', props.tahun)
      add('Semester', props.nomor ?? props.semester)
      add('SKS', props.total_sks)
      break
    default:
      break
  }

  return { label, fields }
}

function styleGraph(viz: NeoVisInstance, accent: string, activeLabel: string | null = null) {
  if (!viz.network || !viz.nodes || !viz.edges) return

  viz.nodes.update(
    viz.nodes.get().map((node) => {
      const raw = readNode(node)
      const props = raw.properties ?? {}
      const label = raw.labels?.[0] ?? 'Node'

      let name = String(
        props.name ??
          props.nama_mk ??
          props.nama_dosen ??
          props.nama_kelas ??
          props.kode_ruangan ??
          props.kode_cpl ??
          props.kode_cpmk ??
          props.jadwal_id ??
          node.label ??
          `#${node.id}`,
      )

      if (label === 'Jadwal') {
        const jadwal = `${props.hari ?? ''} ${props.jam_mulai ?? ''} (${props.tipe_pertemuan ?? ''})`.trim()
        name = jadwal || String(props.jadwal_id ?? '')
      }

      const baseColor = NODE_PALETTE[label] ?? '#64748b'
      const dimmed = activeLabel !== null && activeLabel !== label
      const active = activeLabel === label
      const color = dimmed ? '#565b63' : baseColor
      const border = dimmed ? 'rgba(255, 255, 255, 0.16)' : '#ffffff'
      const size =
        label === 'Matakuliah'
          ? 24
          : label === 'Dosen' || label === 'CPL'
            ? 21
            : label === 'Ruangan'
              ? 19
              : 16

      return {
        id: node.id,
        raw: node.raw ?? node,
        label: name,
        shape: SHAPE_PALETTE[label] ?? 'dot',
        size: active ? size + 4 : size,
        color: {
          background: color,
          border,
          highlight: { background: color, border: dimmed ? border : '#0f172a' },
          hover: { background: color, border: dimmed ? border : '#0f172a' },
        },
        font: {
          color: dimmed ? '#9aa0a6' : '#0f172a',
          size: active ? 12.5 : 12,
          face: 'Plus Jakarta Sans, Inter, system-ui, sans-serif',
          strokeWidth: 3,
          strokeColor: dimmed ? '#141517' : '#f8fafc',
        },
        title: `${label}: ${name}`,
      }
    }),
  )

  viz.edges.update(
    viz.edges.get().map((edge) => {
      const relType = String(edge.raw?.type ?? edge.label ?? 'RELASI')
      const focused = activeLabel !== null
      return {
        id: edge.id,
        raw: edge.raw ?? edge,
        from: edge.from,
        to: edge.to,
        label: relType,
        color: {
          color: focused ? 'rgba(148, 163, 184, 0.26)' : 'rgba(203, 213, 225, 0.42)',
          highlight: focused ? 'rgba(203, 213, 225, 0.45)' : accent,
          hover: focused ? 'rgba(203, 213, 225, 0.45)' : accent,
        },
        font: {
          size: 10,
          face: 'Plus Jakarta Sans, Inter, system-ui, sans-serif',
          color: focused ? 'rgba(203, 213, 225, 0.3)' : '#9aa0a6',
          background: focused ? 'rgba(0, 0, 0, 0)' : 'rgba(16, 18, 20, 0.78)',
          strokeWidth: 0,
        },
        arrows: { to: { enabled: true, scaleFactor: 0.65 } },
      }
    }),
  )
}

function fitGraph(viz: NeoVisInstance, container: HTMLElement, animate = true) {
  const { network, nodes } = viz
  if (!network || !nodes?.length) return

  const animation = animate && { duration: 360, easingFunction: 'easeInOutQuad' }
  if (window.matchMedia('(max-width: 980px)').matches) {
    network.fit({ animation })
    return
  }

  network.redraw?.()
  const canvas = container.querySelector('canvas')
  if (!canvas?.clientWidth || !canvas.clientHeight) return

  let left = Infinity
  let right = -Infinity
  let top = Infinity
  let bottom = -Infinity

  for (const node of nodes.get()) {
    const box = network.getBoundingBox(node.id)
    if (!box) continue
    left = Math.min(left, box.left)
    right = Math.max(right, box.right)
    top = Math.min(top, box.top)
    bottom = Math.max(bottom, box.bottom)
  }

  if (![left, right, top, bottom].every(Number.isFinite)) return

  const fitWidth = canvas.clientWidth / 2
  const scale = Math.min(1, fitWidth / (1.1 * (right - left)), canvas.clientHeight / (1.1 * (bottom - top)))
  network.moveTo?.({
    position: { x: (left + right) / 2, y: (top + bottom) / 2 },
    offset: { x: fitWidth / 2, y: 0 },
    scale,
    animation,
  })
}

export function mountGraph(options: MountOptions): GraphHandle | null {
  const { containerId, cypher, config, onStats, onError, onInspect, onDraw } = options
  const container = document.getElementById(containerId)
  const NeoVis = window.NeoVis

  if (!container || !NeoVis?.default) return null

  const accent = getComputedStyle(container).getPropertyValue('--accent').trim()
  container.innerHTML = ''

  const graphConfig = {
    containerId,
    serverDatabase: config.database || 'neo4j',
    server_database: config.database || 'neo4j',
    neo4j: {
      serverUrl: config.serverUrl,
      serverUser: config.serverUser,
      serverPassword: config.serverPassword,
      driverConfig: {
        database: config.database || 'neo4j',
        connectionTimeout: 8000,
        maxTransactionRetryTime: 5000,
      },
    },
    labels: {
      Matakuliah: { label: 'name' },
      Dosen: { label: 'name' },
      Kelas: { label: 'name' },
      Ruangan: { label: 'name' },
      Jadwal: { label: 'name' },
      CPL: { label: 'name' },
      CPMK: { label: 'name' },
      Pertemuan: { label: 'name' },
      Pustaka: { label: 'name' },
      Kurikulum: { label: 'name' },
      SemesterKurikulum: { label: 'name' },
      SlotPilihan: { label: 'name' },
    },
    relationships: {
      BAGIAN_DARI: { label: 'BAGIAN_DARI' },
      UNTUK_KELAS: { label: 'UNTUK_KELAS' },
      BERLANGSUNG_DI: { label: 'BERLANGSUNG_DI' },
      MENGAMPU: { label: 'MENGAMPU' },
      MENGAJAR: { label: 'MENGAJAR' },
      MENGAMBIL: { label: 'MENGAMBIL' },
      MEMBUTUHKAN_PRASYARAT: { label: 'MEMBUTUHKAN_PRASYARAT' },
      MENDUKUNG_CPL: { label: 'MENDUKUNG_CPL' },
      MEMILIKI_CPMK: { label: 'MEMILIKI_CPMK' },
      MEMILIKI_PERTEMUAN: { label: 'MEMILIKI_PERTEMUAN' },
      MEREFERENSI: { label: 'MEREFERENSI' },
      MEMILIKI_SEMESTER: { label: 'MEMILIKI_SEMESTER' },
      MEMUAT_MK: { label: 'MEMUAT_MK' },
      MEMILIKI_SLOT_PILIHAN: { label: 'MEMILIKI_SLOT_PILIHAN' },
      MENAWARKAN_OPSI: { label: 'MENAWARKAN_OPSI' },
    },
    visConfig: {
      physics: {
        stabilization: { iterations: 100, fit: false },
      },
      interaction: { hover: true, tooltipDelay: 100 },
      nodes: {
        font: {
          face: 'Plus Jakarta Sans, Inter, system-ui, sans-serif',
          size: 12,
          color: '#0f172a',
          strokeWidth: 3,
          strokeColor: '#f8fafc',
        },
        borderWidth: 2.5,
        shadow: {
          enabled: true,
          color: 'rgba(15, 23, 42, 0.12)',
          size: 8,
          x: 0,
          y: 2,
        },
      },
      edges: {
        color: { color: 'rgba(203, 213, 225, 0.42)', highlight: accent, hover: accent },
        width: 1.5,
        smooth: { enabled: true, type: 'curvedCW', roundness: 0.1 },
        arrows: { to: { enabled: true, scaleFactor: 0.65 } },
        font: {
          size: 10,
          face: 'Plus Jakarta Sans, Inter, system-ui, sans-serif',
          background: 'rgba(16, 18, 20, 0.78)',
          strokeWidth: 0,
          color: '#9aa0a6',
        },
      },
      layout: { randomSeed: 7 },
    },
  }

  try {
    const viz = new NeoVis.default(graphConfig) as NeoVisInstance
    let disposed = false

    const edges = viz.edges
    if (edges && !edges._hasSafetyWrapper) {
      edges._hasSafetyWrapper = true
      const originalUpdate = edges.update.bind(edges)

      edges.update = (data: unknown) => {
        const fixEdge = (edge: GraphEdge) => {
          if (!edge) return
          const idText = String(edge.id)
          if (
            !edge.id ||
            edge.id === Infinity ||
            edge.id === -Infinity ||
            idText.includes('undefined')
          ) {
            const fromId = edge.from ?? edge.raw?.startNode ?? edge.raw?.start
            const toId = edge.to ?? edge.raw?.endNode ?? edge.raw?.end
            const relType = edge.raw?.type ?? 'RELASI'
            edge.id = `${String(fromId)}_${relType}_${String(toId)}`
          }
        }

        if (Array.isArray(data)) data.forEach((item) => fixEdge(item as GraphEdge))
        else if (data) fixEdge(data as GraphEdge)

        return originalUpdate(data)
      }
    }

    viz.registerOnEvent('completed', () => {
      if (disposed) {
        viz.network?.destroy?.()
        return
      }

      styleGraph(viz, accent)
      onStats({
        nodes: viz.nodes?.length ?? 0,
        edges: viz.edges?.length ?? 0,
      })

      // vis-network repaints into its <canvas> without touching the DOM,
      // so the glass shader has to be nudged whenever pixels land there.
      if (onDraw) viz.network?.on('afterDrawing', () => onDraw())

      viz.network?.once('stabilizationIterationsDone', () => fitGraph(viz, container, false))

      viz.network?.on('click', (params) => {
        if (!params.nodes?.length) {
          onInspect(null)
          return
        }

        const nodeId = params.nodes[0]
        const node = viz.nodes?.get().find((item) => String(item.id) === String(nodeId))
        onInspect(node ? buildInspection(node) : null)
      })
    })

    viz.registerOnEvent('error', () => {
      if (!disposed) onError()
    })
    viz.renderWithCypher(cypher)

    return {
      fit: () => fitGraph(viz, container),
      zoomIn: () => {
        const current = viz.network?.getScale?.() ?? 1
        viz.network?.moveTo?.({
          scale: Math.min(current * 1.28, 3),
          animation: { duration: 220, easingFunction: 'easeInOutQuad' },
        })
      },
      zoomOut: () => {
        const current = viz.network?.getScale?.() ?? 1
        viz.network?.moveTo?.({
          scale: Math.max(current / 1.28, 0.25),
          animation: { duration: 220, easingFunction: 'easeInOutQuad' },
        })
      },
      freeze: () => viz.network?.setOptions({ physics: false }),
      resume: () => viz.network?.setOptions({ physics: true }),
      highlightLabel: (label: string | null) => {
        styleGraph(viz, accent, label)
      },
      redraw: () => viz.network?.redraw?.(),
      destroy: () => {
        disposed = true
        try {
          viz.network?.destroy?.()
        } catch {
          // vis-network may already be torn down.
        }
        container.innerHTML = ''
      },
    }
  } catch {
    return null
  }
}
