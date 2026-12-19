import { AnimatePresence, motion } from 'motion/react'
import type { Toast } from '../lib/useToasts'
import { EASE_OUT, SPRING_SNAPPY } from '../lib/motion'

interface Props {
  toasts: Toast[]
  onDismiss: (id: number) => void
}

/**
 * Bottom-center status messages. Click a toast to dismiss it early.
 * Enters from below with a spring, exits faster along the same path —
 * the container always renders so exits can play out.
 */
export function Toasts({ toasts, onDismiss }: Props) {
  return (
    <div
      className="pointer-events-none fixed left-1/2 z-50 flex w-full max-w-sm -translate-x-1/2 flex-col items-center gap-2 px-4"
      style={{ bottom: 'calc(1.25rem + env(safe-area-inset-bottom, 0px))' }}
      role="status"
      aria-live="polite"
    >
      <AnimatePresence initial={false}>
        {toasts.map((t) => (
          <motion.button
            key={t.id}
            layout
            type="button"
            onClick={() => onDismiss(t.id)}
            title="Dismiss"
            initial={{ opacity: 0, y: 12, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 6, scale: 0.97, transition: { duration: 0.15, ease: EASE_OUT } }}
            transition={SPRING_SNAPPY}
            whileTap={{ scale: 0.97 }}
            style={{ transformOrigin: 'bottom center' }}
            className={`pointer-events-auto w-auto cursor-pointer rounded-md px-4 py-2.5 text-sm font-medium text-blade shadow-lg ${
              t.tone === 'error' ? 'bg-mark-deep' : 'bg-ink'
            }`}
          >
            {t.text}
          </motion.button>
        ))}
      </AnimatePresence>
    </div>
  )
}
