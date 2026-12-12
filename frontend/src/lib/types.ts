export interface Neo4jConfig {
  serverUrl: string
  serverUser: string
  serverPassword: string
  database: string
}

export interface VectorInfo {
  backend?: string
  index?: string
  state?: string
  population_percent?: number
  chunks?: number
  model?: string
  error?: string
}

export type ModelProvider = 'groq' | 'agnes'

export interface SystemStatus {
  neo4j?: string
  neo4j_ready?: boolean
  neo4j_error?: string
  groq_ready?: boolean
  groq_error?: string
  agnes_configured?: boolean
  models?: Record<ModelProvider, string>
  db?: string
  model?: string
  mode?: string
  node_labels?: number
  relationship_types?: number
  label_counts?: Record<string, number>
  vector?: VectorInfo
}

export interface VectorRow {
  kode_mk?: string
  nama_mk?: string
  jenis_mk?: string
  semester?: string | number
  bagian?: string
  minggu_ke?: string | number
  teks?: string
  score?: number
  prasyarat?: string[]
  cpl?: string[]
}

export type EvidenceRow = Record<string, unknown>

export interface AskResult {
  answer: string
  cypher: string
  visual_cypher: string
  evidence: EvidenceRow[]
  vector_evidence: VectorRow[]
  result_count: number
  mode: string
  database: string
  provider: ModelProvider
  model: string
}

export interface ProcessStep {
  id: number
  label: string
  state: 'active' | 'done'
}

export interface UserMessage {
  kind: 'user'
  id: string
  text: string
}

export interface AssistantMessage {
  kind: 'assistant'
  id: string
  status: 'streaming' | 'done' | 'error'
  steps: ProcessStep[]
  activeLabel: string
  result?: AskResult
  error?: string
}

export type ChatMessage = UserMessage | AssistantMessage
