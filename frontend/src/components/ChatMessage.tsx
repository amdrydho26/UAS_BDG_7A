import Accessories from './Accessories'
import AnswerProse from './AnswerProse'
import ProcessCard from './ProcessCard'
import { GraphIcon } from './icons'
import type { ChatMessage as ChatMessageType } from '../lib/types'

interface ChatMessageProps {
  message: ChatMessageType
  graphActive: boolean
  onShowGraph: (id: string) => void
}

export default function ChatMessage({ message, graphActive, onShowGraph }: ChatMessageProps) {
  if (message.kind === 'user') {
    return (
      <div className="msg user" id={`msg-${message.id}`}>
        <div className="bubble">{message.text}</div>
      </div>
    )
  }

  return (
    <div className="msg ai" id={`msg-${message.id}`}>
      {message.result && <AnswerProse markdown={message.result.answer} />}

      {(message.result?.visual_cypher || message.result?.cypher) && !graphActive && (
        <button type="button" className="graph-link" onClick={() => onShowGraph(message.id)}>
          <GraphIcon />
          <span>Lihat graf</span>
        </button>
      )}

      <ProcessCard status={message.status} steps={message.steps} activeLabel={message.activeLabel} />

      {message.status === 'error' && message.error && (
        <p className="error-note">{message.error}</p>
      )}

      {message.result?.cypher && <Accessories result={message.result} />}
    </div>
  )
}
