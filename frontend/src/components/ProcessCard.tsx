import { useId, useState } from 'react'
import type { ProcessStep } from '../lib/types'
import { CheckIcon, ChevronDownIcon } from './icons'

interface ProcessCardProps {
  status: 'streaming' | 'done' | 'error'
  steps: ProcessStep[]
  activeLabel: string
}

export default function ProcessCard({ status, steps, activeLabel }: ProcessCardProps) {
  const [expanded, setExpanded] = useState(false)
  const bodyId = useId()

  const title =
    status === 'error'
      ? 'Proses terhenti'
      : status === 'done'
        ? `Selesai dalam ${steps.length} langkah`
        : activeLabel || 'Memproses pertanyaan...'

  return (
    <div className={`process ${expanded ? 'is-open' : ''}`}>
      <button
        type="button"
        className="process-head"
        onClick={() => setExpanded((value) => !value)}
        aria-expanded={expanded}
        aria-controls={bodyId}
      >
        <span className={`process-state ${status}`}>
          {status === 'streaming' ? (
            <span className="spinner" />
          ) : status === 'error' ? (
            '!'
          ) : (
            <CheckIcon />
          )}
        </span>
        <span className="process-title">{title}</span>
        <ChevronDownIcon className="process-chevron" />
      </button>

      <div className="process-body" id={bodyId}>
        <ol className="steps">
          {steps.map((step) => (
            <li className={`step ${step.state}`} key={step.id}>
              <span className="step-mark">
                {step.state === 'done' ? <CheckIcon /> : <span className="spinner" />}
              </span>
              <span className="step-label">{step.label}</span>
            </li>
          ))}
        </ol>
      </div>
    </div>
  )
}
