import { useEffect, useId, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import type { ModelProvider } from '../lib/types'
import { BoltIcon, CheckIcon } from './icons'

interface ModelPickerProps {
  provider: ModelProvider
  models?: Record<ModelProvider, string>
  busy: boolean
  onChange: (provider: ModelProvider) => void
}

export default function ModelPicker({ provider, models, busy, onChange }: ModelPickerProps) {
  const pickerRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const optionRefs = useRef<(HTMLButtonElement | null)[]>([])
  const menuId = useId()
  const [open, setOpen] = useState(false)
  const [focusedIndex, setFocusedIndex] = useState(0)
  const options = [
    { id: 'groq', name: 'Groq', model: models?.groq.replace(/^openai\//, '') ?? 'gpt-oss-120b' },
    { id: 'agnes', name: 'Agnes', model: models?.agnes ?? 'agnes-3.0-flash' },
  ] as const
  const currentIndex = provider === 'agnes' ? 1 : 0
  const current = options[currentIndex]
  const expanded = open && !busy

  useEffect(() => {
    if (expanded) optionRefs.current[focusedIndex]?.focus()
  }, [expanded, focusedIndex])

  useEffect(() => {
    if (!expanded) return
    const dismissOutside = (event: PointerEvent) => {
      if (event.target instanceof Node && !pickerRef.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', dismissOutside)
    return () => document.removeEventListener('pointerdown', dismissOutside)
  }, [expanded])

  const show = () => {
    setFocusedIndex(currentIndex)
    setOpen(true)
  }

  const closeAndFocus = () => {
    setOpen(false)
    triggerRef.current?.focus()
  }

  const handleKeyDown = (event: KeyboardEvent) => {
    switch (event.key) {
      case 'Escape':
        event.stopPropagation()
        closeAndFocus()
        break
      case 'ArrowDown':
        setFocusedIndex((index) => (index + 1) % options.length)
        break
      case 'ArrowUp':
        setFocusedIndex((index) => (index - 1 + options.length) % options.length)
        break
      case 'Home':
        setFocusedIndex(0)
        break
      case 'End':
        setFocusedIndex(options.length - 1)
        break
      case 'Tab':
        if (!event.shiftKey) return
        closeAndFocus()
        break
      default:
        return
    }
    event.preventDefault()
  }

  return (
    <div
      className="model-picker"
      ref={pickerRef}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
      }}
    >
      <button
        ref={triggerRef}
        type="button"
        className="model-trigger"
        aria-label={`Model jawaban: ${current.name}, ${current.model}`}
        aria-haspopup="menu"
        aria-expanded={expanded}
        aria-controls={expanded ? menuId : undefined}
        disabled={busy}
        onClick={() => (expanded ? closeAndFocus() : show())}
        onKeyDown={(event) => {
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault()
            show()
          }
        }}
      >
        <BoltIcon />
        <span className="model-trigger-label">Model</span>
        <span className="model-trigger-current">{current.model}</span>
      </button>

      {expanded && (
        <div id={menuId} className="model-menu" role="menu" aria-label="Pilih model jawaban" onKeyDown={handleKeyDown}>
          {options.map(({ id, name, model }, index) => (
            <button
              key={id}
              ref={(element) => { optionRefs.current[index] = element }}
              type="button"
              className="model-option"
              role="menuitemradio"
              aria-checked={id === provider}
              tabIndex={index === focusedIndex ? 0 : -1}
              onFocus={() => setFocusedIndex(index)}
              onClick={() => {
                onChange(id)
                closeAndFocus()
              }}
            >
              <span className="model-option-text">
                <span className="model-option-name">{name}</span>
                <span className="model-option-id">{model}</span>
              </span>
              {id === provider && <CheckIcon className="model-option-check" />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}