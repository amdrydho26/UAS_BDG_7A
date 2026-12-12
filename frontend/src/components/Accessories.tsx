import { useState } from 'react'
import type { AskResult, VectorRow } from '../lib/types'
import { CheckIcon, ChevronDownIcon, CopyIcon } from './icons'

function formatCell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'object') {
    try {
      return JSON.stringify(value)
    } catch {
      return String(value)
    }
  }
  return String(value)
}

function DataTable({ rows }: { rows: Record<string, unknown>[] }) {
  if (!rows.length) {
    return <p className="empty-note">Tidak ada baris data tabular.</p>
  }

  const columns = Object.keys(rows[0])

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column}>{column}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {columns.map((column) => (
                <td key={column}>{formatCell(row[column])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function VectorTable({ rows }: { rows: VectorRow[] }) {
  if (!rows.length) {
    return <p className="empty-note">Tidak ada hasil Vector Search.</p>
  }

  return (
    <div className="table-wrap">
      <table className="vector-table">
        <thead>
          <tr>
            <th>Mata Kuliah</th>
            <th>Bagian</th>
            <th>Skor</th>
            <th>Konteks RPS</th>
            <th>Prasyarat</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => {
            const syarat =
              Array.isArray(row.prasyarat) && row.prasyarat.length
                ? row.prasyarat.join(', ')
                : '—'
            const score =
              row.score !== undefined && row.score !== null
                ? Number(row.score).toFixed(4)
                : '—'

            return (
              <tr key={index}>
                <td className="cell-strong">{row.nama_mk || '—'}</td>
                <td>
                  <span className="soft-chip">{row.bagian || '—'}</span>
                </td>
                <td className="cell-mono">{score}</td>
                <td className="cell-context">{row.teks || '—'}</td>
                <td className="cell-muted">{syarat}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

interface AccessoriesProps {
  result: AskResult
}

export default function Accessories({ result }: AccessoriesProps) {
  const [cypherOpen, setCypherOpen] = useState(false)
  const [dataOpen, setDataOpen] = useState(false)
  const [vectorOpen, setVectorOpen] = useState(false)
  const [copied, setCopied] = useState(false)

  const rows = result.evidence ?? []
  const vectorRows = result.vector_evidence ?? []
  const count = result.result_count ?? rows.length

  const copyCypher = async () => {
    try {
      await navigator.clipboard.writeText(result.cypher)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1500)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="extras">
      <div className={`extra ${cypherOpen ? 'open' : ''}`}>
        <button type="button" className="extra-toggle" onClick={() => setCypherOpen((v) => !v)}>
          <span>Kueri Cypher</span>
          <ChevronDownIcon className="extra-caret" />
        </button>
        <div className="extra-body">
          <div className="code-wrap">
            <pre className="code-block">{result.cypher}</pre>
            <button
              type="button"
              className={`copy-btn ${copied ? 'copied' : ''}`}
              onClick={copyCypher}
              title={copied ? 'Kueri tersalin' : 'Salin kueri Cypher'}
              aria-label={copied ? 'Kueri tersalin' : 'Salin kueri Cypher'}
            >
              {copied ? <CheckIcon /> : <CopyIcon />}
              <span>{copied ? 'Tersalin' : 'Salin'}</span>
            </button>
          </div>
        </div>
      </div>

      <div className={`extra ${dataOpen ? 'open' : ''}`}>
        <button type="button" className="extra-toggle" onClick={() => setDataOpen((v) => !v)}>
          <span>Data mentah</span>
          <span className="extra-count">{count} baris</span>
          <ChevronDownIcon className="extra-caret" />
        </button>
        <div className="extra-body">
          <DataTable rows={rows} />
        </div>
      </div>

      {vectorRows.length > 0 && (
        <div className={`extra ${vectorOpen ? 'open' : ''}`}>
          <button type="button" className="extra-toggle" onClick={() => setVectorOpen((v) => !v)}>
            <span>Konteks semantik</span>
            <span className="extra-count">{vectorRows.length} hasil</span>
            <ChevronDownIcon className="extra-caret" />
          </button>
          <div className="extra-body">
            <VectorTable rows={vectorRows} />
          </div>
        </div>
      )}
    </div>
  )
}
