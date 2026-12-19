import { useCallback, useRef, useState } from 'react'

export interface Toast {
  id: number
  text: string
  tone: 'plain' | 'error'
}

/** Tiny toast queue: max three on screen, each auto-dismisses after 3.6s. */
export function useToasts() {
  const [toasts, setToasts] = useState<Toast[]>([])
  const nextId = useRef(1)

  const dismiss = useCallback((id: number) => {
    setToasts((ts) => ts.filter((t) => t.id !== id))
  }, [])

  const push = useCallback(
    (text: string, tone: Toast['tone'] = 'plain') => {
      const id = nextId.current++
      setToasts((ts) => [...ts.slice(-2), { id, text, tone }])
      window.setTimeout(() => dismiss(id), 3600)
    },
    [dismiss],
  )

  return { toasts, push, dismiss }
}