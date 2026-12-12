import { useState } from 'react'
import Accessories from './Accessories'
import AnswerProse from './AnswerProse'
import ProcessCard from './ProcessCard'
import { CheckIcon, CopyIcon, GraphIcon, SparkleIcon } from './icons'
import type { ChatMessage as ChatMessageType } from '../lib/types'

interface ChatMessageProps {
  message: ChatMessageType
  graphActive: boolean
  onShowGraph: (id: string) => void
}

export default function ChatMessage({ message, graphActive, onShowGraph }: ChatMessageProps) {
  const [copied, setCopied] = useState(false)

  if (message.kind === 'user') {
    return (
      <div className="msg user" id={`msg-${message.id}`}>
        <div className="bubble">{message.text}</div>
      </div>
    )
  }

  const copyAnswer = async () => {
    if (!message.result?.answer) return
    try {
      await navigator.clipboard.writeText(message.result.answer)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="msg ai" id={`msg-${message.id}`}>
      <div className="ai-head">
        <span className="ai-avatar">
          <SparkleIcon />
        </span>
        <span className="ai-name">GraphRAG</span>
        <span className="ai-tag">Hybrid</span>

        {message.result && (
          <div className="ai-actions">
            <button
              type="button"
              className={`msg-action ${copied ? 'copied' : ''}`}
              onClick={copyAnswer}
              title="Salin jawaban"
              aria-label="Salin jawaban"
            >
              {copied ? <CheckIcon /> : <CopyIcon />}
              <span>{copied ? 'Disalin' : 'Salin'}</span>
            </button>

            <button
              type="button"
              className={`graph-link ${graphActive ? 'active' : ''}`}
              onClick={() => onShowGraph(message.id)}
            >
              <GraphIcon />
              <span>{graphActive ? 'Di kanvas' : 'Lihat graf'}</span>
            </button>
          </div>
        )}
      </div>

      <div className="ai-body">
        <ProcessCard
          status={message.status}
          steps={message.steps}
          activeLabel={message.activeLabel}
        />

        {message.status === 'error' && message.error && (
          <p className="error-note">{message.error}</p>
        )}

        {message.result && (
          <>
            <AnswerProse markdown={message.result.answer} />
            <Accessories result={message.result} />
          </>
        )}
      </div>
    </div>
  )
}
