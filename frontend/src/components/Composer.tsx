import { useEffect, useRef } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { PlusIcon, SendIcon } from './icons'

interface ComposerProps {
  value: string
  busy: boolean
  onChange: (value: string) => void
  onSubmit: () => void
  onNewChat: () => void
}

export default function Composer({ value, busy, onChange, onSubmit, onNewChat }: ComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 180)}px`
  }, [value])

  const submit = () => {
    if (!value.trim() || busy) return
    onSubmit()
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    submit()
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <div className="composer-dock">
      <form className="composer" onSubmit={handleSubmit}>
        <textarea
          ref={textareaRef}
          className="composer-input"
          rows={1}
          placeholder="Tanyakan sesuatu tentang akademik UIR..."
          value={value}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={handleKeyDown}
          required
        />

        <div className="composer-bar">
          <button
            type="button"
            className="composer-tool"
            onClick={onNewChat}
            disabled={busy}
            title="Percakapan baru"
            aria-label="Percakapan baru"
          >
            <PlusIcon />
            <span>Chat baru</span>
          </button>

          <span className="composer-hint-inline">Enter kirim · Shift+Enter baris baru</span>

          {value.trim().length > 0 && (
            <span
              className={`composer-count ${
                value.trim().length < 3 || value.trim().length > 500 ? 'warn' : ''
              }`}
            >
              {value.trim().length}/500
            </span>
          )}

          <button
            type="submit"
            className="send-btn"
            disabled={busy || value.trim().length < 3 || value.trim().length > 500}
            title="Kirim pesan"
            aria-label="Kirim pesan"
          >
            {busy ? <span className="spinner dark" /> : <SendIcon />}
          </button>
        </div>
      </form>

      <p className="composer-note">
        GraphRAG menyusun jawaban dari fakta graf Neo4j dan konteks RPS.
      </p>
    </div>
  )
}
