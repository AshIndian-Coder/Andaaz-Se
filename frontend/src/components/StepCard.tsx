import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import type { RecipeStep } from '../api/types'
import { fmtPct, fmtTime } from '../lib/format'
import { EASE_OUT, SPRING_SNAPPY, stepItem } from '../lib/motion'
import { IconAlert, IconCheck, IconPencil } from './icons'

interface Props {
  step: RecipeStep
  /** True when the video's playhead is inside this step's time range. */
  isCurrent: boolean
  hasVideo: boolean
  onSeek: (t: number) => void
  onToggleConfirm: (id: string) => void
  onEditText: (id: string, text: string) => void
  pushToast: (text: string, tone?: 'plain' | 'error') => void
}

/**
 * One step on the tape: its number in the ruler gutter, the clip time, the
 * agent's confidence, the evidence frame, the vague words dadi actually said
 * next to what they were measured down to — and the two human moves that
 * matter here: edit it, confirm it.
 */
export function StepCard({ step, isCurrent, hasVideo, onSeek, onToggleConfirm, onEditText, pushToast }: Props) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(step.text)
  const cue = step.cueFrame

  const saveEdit = () => {
    const trimmed = text.trim()
    if (!trimmed) {
      pushToast('A step can\'t be empty — keep the original or write the step out.', 'error')
      return
    }
    onEditText(step.id, trimmed)
    setEditing(false)
  }

  const cancelEdit = () => {
    setEditing(false)
    setText(step.text)
  }

  return (
    <motion.li
      variants={stepItem}
      className="relative border-b border-seam py-5 pl-14 pr-1 last:border-b-0"
    >
      <span
        aria-hidden="true"
        className={`absolute left-[22px] top-6 flex h-7 w-7 items-center justify-center rounded-sm font-display text-sm font-bold tabular-nums transition-colors duration-200 ${
          isCurrent ? 'bg-mark text-blade' : 'bg-blade text-ink'
        }`}
      >
        {step.index}
      </span>

      <div className="flex flex-wrap items-center gap-2">
        <motion.button
          type="button"
          whileTap={{ scale: 0.94 }}
          transition={{ duration: 0.1 }}
          onClick={() => onSeek(step.timeSec)}
          disabled={!hasVideo}
          aria-label={`Jump the video to ${fmtTime(step.timeSec)}`}
          title={hasVideo ? `Jump to ${fmtTime(step.timeSec)}` : 'No clip attached to this result'}
          className={`cursor-pointer rounded border px-2 py-0.5 font-display text-sm font-semibold tabular-nums transition-colors duration-150 ${
            isCurrent
              ? 'border-mark text-mark-deep'
              : 'border-seam bg-panel text-ink-soft hover:border-ink-faint hover:text-ink'
          } ${hasVideo ? '' : 'cursor-not-allowed opacity-60'}`}
        >
          {fmtTime(step.timeSec)}
        </motion.button>

        <span className="text-xs tabular-nums text-ink-faint" title="Agent confidence that this step matches the clip">
          {fmtPct(step.confidence)} confidence
        </span>

        <AnimatePresence initial={false} mode="popLayout">
          {step.needsCheck && !step.confirmed && (
            <motion.span
              key="needs-check"
              initial={{ opacity: 0, scale: 0.9, y: 2 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.9, transition: { duration: 0.12, ease: EASE_OUT } }}
              transition={SPRING_SNAPPY}
              className="chip border-warn/50 bg-warn/10 text-warn"
            >
              <IconAlert className="h-3 w-3" />
              Needs checking
            </motion.span>
          )}
          {step.confirmed && (
            <motion.span
              key="confirmed"
              initial={{ opacity: 0, scale: 0.9, y: 2 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.9, transition: { duration: 0.12, ease: EASE_OUT } }}
              transition={SPRING_SNAPPY}
              className="chip border-kept/50 bg-kept/10 text-kept"
            >
              <IconCheck className="h-3 w-3" />
              Confirmed
            </motion.span>
          )}
        </AnimatePresence>
        {step.edited && <span className="text-xs text-ink-faint">edited</span>}

        {!editing && (
          <span className="ml-auto flex items-center">
            <button
              type="button"
              className="icon-btn"
              onClick={() => setEditing(true)}
              aria-label={`Edit step ${step.index}`}
              title="Edit step text"
            >
              <IconPencil className="h-4 w-4" />
            </button>
            <button
              type="button"
              className={`icon-btn ${step.confirmed ? 'text-kept hover:text-kept' : ''}`}
              onClick={() => onToggleConfirm(step.id)}
              aria-pressed={step.confirmed}
              aria-label={step.confirmed ? `Unconfirm step ${step.index}` : `Confirm step ${step.index}`}
              title={step.confirmed ? 'Undo confirmation' : 'Confirm this step is right'}
            >
              <IconCheck className="h-4 w-4" />
            </button>
          </span>
        )}
      </div>

      <AnimatePresence mode="wait" initial={false}>
        {editing ? (
          <motion.div
            key="editor"
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4, transition: { duration: 0.12, ease: EASE_OUT } }}
            transition={{ duration: 0.18, ease: EASE_OUT }}
            className="mt-3"
          >
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Escape') cancelEdit()
              }}
              rows={3}
              autoFocus
              aria-label={`Edit text for step ${step.index}`}
              className="w-full rounded-md border border-seam bg-raise p-3 text-base leading-relaxed text-ink focus:border-ink-faint"
            />
            <div className="mt-2 flex gap-2">
              <button type="button" className="btn btn-ink" onClick={saveEdit}>
                Save step
              </button>
              <button type="button" className="btn btn-quiet" onClick={cancelEdit}>
                Cancel
              </button>
            </div>
          </motion.div>
        ) : (
          <motion.p
            key="text"
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4, transition: { duration: 0.12, ease: EASE_OUT } }}
            transition={{ duration: 0.18, ease: EASE_OUT }}
            className="mt-2 text-[15px] leading-relaxed text-ink"
          >
            {step.text}
          </motion.p>
        )}
      </AnimatePresence>

      {step.dadiSaid && (
        <p className="mt-3 inline-flex flex-wrap items-center gap-x-2 gap-y-1 rounded-md border border-seam bg-blade px-3 py-1.5 text-sm">
          <span lang="hi" className="text-ink-soft">
            “{step.dadiSaid}”
          </span>
          {step.measure && (
            <>
              <span aria-hidden="true" className="text-ink-faint">
                →
              </span>
              <span className="font-display font-semibold text-ink">{step.measure}</span>
            </>
          )}
        </p>
      )}

      {cue && (
        <div className="mt-3 flex items-start gap-3">
          <motion.button
            type="button"
            whileTap={{ scale: 0.98 }}
            transition={{ duration: 0.1 }}
            onClick={() => onSeek(cue.timeSec)}
            disabled={!hasVideo}
            aria-label={`Jump the video to the cue frame at ${fmtTime(cue.timeSec)}`}
            className={`shrink-0 overflow-hidden rounded-md border border-seam bg-blade transition-colors duration-150 ${
              hasVideo ? 'cursor-pointer hover:border-ink-faint' : 'cursor-not-allowed opacity-60'
            }`}
          >
            <img
              src={cue.url}
              alt={`Cue frame at ${fmtTime(cue.timeSec)}: ${cue.label}`}
              className="block h-auto w-32 sm:w-40"
              loading="lazy"
            />
          </motion.button>
          <div className="text-xs leading-snug">
            <p className="text-ink-faint">Cue frame</p>
            <p className="font-display text-sm font-semibold tabular-nums text-ink-soft">{fmtTime(cue.timeSec)}</p>
            <p className="mt-0.5 text-ink-faint">{cue.label}</p>
          </div>
        </div>
      )}
    </motion.li>
  )
}