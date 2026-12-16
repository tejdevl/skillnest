import { useEffect, useId, useRef, useState } from 'react'
import { Ellipsis } from 'lucide-react'

export function ActionMenu({ label, className = '', triggerContent, triggerLabel, children }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const container = useRef(null)
  const trigger = useRef(null)

  useEffect(() => {
    if (!open) return
    function dismiss(event) {
      if (!container.current?.contains(event.target)) setOpen(false)
    }
    document.addEventListener('pointerdown', dismiss)
    return () => document.removeEventListener('pointerdown', dismiss)
  }, [open])

  function closeAndFocus() {
    trigger.current?.focus({ preventScroll: true })
    setOpen(false)
  }

  return (
    <div className={`action-menu ${className}`} ref={container}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
      }}
      onKeyDown={(event) => {
        if (!open || event.key !== 'Escape') return
        event.preventDefault()
        event.stopPropagation()
        closeAndFocus()
      }}>
      <button ref={trigger} className="button secondary action-menu-trigger" type="button"
        aria-label={triggerLabel || `More actions for ${label}`} title={triggerLabel}
        aria-expanded={open} aria-controls={open ? id : undefined}
        onClick={(event) => {
          event.currentTarget.focus({ preventScroll: true })
          setOpen((current) => !current)
        }}>
        {triggerContent || <Ellipsis size={18} aria-hidden="true" />}
      </button>
      {open && (
        <div className="action-menu-panel" id={id} onClick={(event) => {
          if (event.target.closest('button:enabled, a[href]')) closeAndFocus()
        }}>
          {children}
        </div>
      )}
    </div>
  )
}
