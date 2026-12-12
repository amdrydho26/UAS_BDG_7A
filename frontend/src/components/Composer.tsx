import { useLayoutEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import type { ModelProvider } from '../lib/types'
import ModelPicker from './ModelPicker'
import { PlusIcon, SendIcon } from './icons'

interface ComposerProps {
  busy: boolean
  provider: ModelProvider
  models?: Record<ModelProvider, string>
  onProviderChange: (provider: ModelProvider) => void
  onSubmit: (question: string) => void
  onNewChat: () => void
}

export default function Composer({ busy, provider, models, onProviderChange, onSubmit, onNewChat }: ComposerProps) {
  const [draft, setDraft] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const question = draft.trim()
  const length = question.length
  const valid = length >= 3 && length <= 500

  useLayoutEffect(() => {
    if (CSS.supports('field-sizing', 'content')) return
    const textarea = textareaRef.current
    if (!textarea) return
    textarea.style.height = 'auto'
    textarea.style.height = `${textarea.scrollHeight}px`
  }, [draft])

  const submit = () => {
    if (!valid || busy) return
    setDraft('')
    onSubmit(question)
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    submit()
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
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
          placeholder="Tanya soal akademik UIR..."
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          required
        />

        <div className="composer-bar">
          <button
            type="button"
            className="composer-tool"
            onClick={() => {
              setDraft('')
              onNewChat()
            }}
            disabled={busy}
            title="Percakapan baru"
            aria-label="Percakapan baru"
          >
            <PlusIcon />
            <span>Chat baru</span>
          </button>

          <ModelPicker provider={provider} models={models} busy={busy} onChange={onProviderChange} />

          {length > 0 && (
            <span className={`composer-count${valid ? '' : ' warn'}`}>
              {length}/500
            </span>
          )}

          <button
            type="submit"
            className="send-btn"
            disabled={busy || !valid}
            title="Kirim pesan"
            aria-label="Kirim pesan"
          >
            {busy ? <span className="spinner dark" /> : <SendIcon />}
          </button>
        </div>
      </form>
    </div>
  )
}
