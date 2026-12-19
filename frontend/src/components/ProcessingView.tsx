import { useEffect, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import type { Job, RecipeApi, StageStatus } from '../api/types'
import { fmtBytes, fmtPct, fmtTime } from '../lib/format'
import { EASE_OUT, SPRING_SNAPPY } from '../lib/motion'
import { IconAlert, IconCheck, IconFilm, IconX } from './icons'

interface Props {
  job: Job
  api: RecipeApi
  onOpenRecipe: (job: Job) => void
  onBack: () => void
}

/**
 * Screen 2 — the pipeline at work. Polls the job, renders the four stages in
 * order with live progress, streams transcript lines as they're transcribed,
 * and opens the recipe the moment the job is done.
 */
export function ProcessingView({ job, api, onOpenRecipe, onBack }: Props) {
  const [current, setCurrent] = useState<Job>(job)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [retryNonce, setRetryNonce] = useState(0)

  // Poll until the job leaves "running".
  useEffect(() => {
    let alive = true
    let timer = 0
    const tick = async () => {
      try {
        const next = await api.getJob(job.id)
        if (!alive) return
        setCurrent(next)
        setLoadError(null)
        if (next.status === 'running') timer = window.setTimeout(tick, 600)
      } catch (e) {
        if (!alive) return
        setLoadError(e instanceof Error ? e.message : 'Lost contact with the pipeline.')
      }
    }
    timer = window.setTimeout(tick, 600)
    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [job.id, api, retryNonce])

  // Once it's done, give the "Recipe ready" banner a beat, then open the recipe.
  useEffect(() => {
    if (current.status !== 'done' || !current.recipe) return
    const timer = window.setTimeout(() => onOpenRecipe(current), 1100)
    return () => window.clearTimeout(timer)
  }, [current, onOpenRecipe])

  const recipe = current.recipe
  const needsCount = recipe ? recipe.steps.filter((s) => s.needsCheck && !s.confirmed).length : 0
  const transcript = (current.transcript ?? []).slice(-2)

  return (
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <IconFilm className="h-5 w-5 shrink-0 text-ink-faint" />
          <div className="min-w-0">
            <p className="truncate font-display text-lg font-semibold text-ink">{current.fileName}</p>
            <p className="text-xs text-ink-faint tabular-nums">
              {fmtBytes(current.fileSize)} ·{' '}
              {current.status === 'done' ? 'ready' : current.status === 'error' ? 'failed' : 'processing…'}
            </p>
          </div>
        </div>
        <button type="button" className="btn btn-quiet" onClick={onBack}>
          Start over
        </button>
      </div>

      <ol className="mt-8 rounded-lg border border-seam bg-panel px-5 py-1" aria-label="Pipeline stages">
        {current.stages.map((stage, i) => (
          <motion.li
            key={stage.id}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.25, ease: EASE_OUT, delay: i * 0.05 }}
            className="grid grid-cols-[24px_minmax(0,1fr)_auto] items-start gap-x-3 border-b border-seam py-4 last:border-b-0"
          >
            <StatusGlyph status={stage.status} />

            <div className="min-w-0">
              <p
                className={`font-display text-base font-semibold ${
                  stage.status === 'pending' ? 'text-ink-faint' : 'text-ink'
                }`}
              >
                {stage.label}
              </p>
              {stage.detail && (
                <p className="mt-0.5 min-h-5 text-sm leading-snug text-ink-soft">{stage.detail}</p>
              )}

              {stage.id === 'transcribe' && transcript.length > 0 && (
                <div className="mt-2 space-y-1 border-l-2 border-seam pl-3">
                  <AnimatePresence initial={false}>
                    {transcript.map((line) => (
                      <motion.p
                        key={line.t}
                        initial={{ opacity: 0, y: 4 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, transition: { duration: 0.12, ease: EASE_OUT } }}
                        transition={{ duration: 0.2, ease: EASE_OUT }}
                        className="text-xs leading-snug text-ink-faint"
                      >
                        <span className="font-display font-semibold tabular-nums text-ink-soft">
                          [{fmtTime(line.t)}]
                        </span>{' '}
                        {line.text}
                      </motion.p>
                    ))}
                  </AnimatePresence>
                </div>
              )}

              {stage.status === 'active' && (
                <div className="mt-2 h-1 overflow-hidden rounded-full bg-seam" aria-hidden="true">
                  <motion.div
                    initial={{ scaleX: 0.02 }}
                    animate={{ scaleX: Math.max(0.02, stage.progress) }}
                    transition={{ duration: 0.45, ease: 'linear' }}
                    className="h-full w-full origin-left rounded-full bg-mark"
                  />
                </div>
              )}
            </div>

            <span
              className={`pt-0.5 font-display text-sm font-semibold tabular-nums ${
                stage.status === 'active' ? 'text-mark-deep' : 'text-ink-faint'
              }`}
            >
              {stage.status === 'active' ? fmtPct(stage.progress) : ''}
            </span>
          </motion.li>
        ))}
      </ol>

      {current.status === 'done' && recipe && (
        <motion.div
          initial={{ opacity: 0, y: 8, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={SPRING_SNAPPY}
          className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-md border border-kept/50 bg-kept/10 px-4 py-3"
        >
          <p className="text-sm font-semibold text-kept">
            Recipe ready — {recipe.steps.length} steps, {needsCount} to check.
          </p>
          <button type="button" className="btn btn-ink" onClick={() => onOpenRecipe(current)}>
            Open recipe
          </button>
        </motion.div>
      )}

      {current.status === 'error' && (
        <motion.div
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, ease: EASE_OUT }}
          className="mt-6 rounded-md border border-mark/40 bg-mark/8 px-4 py-3"
        >
          <p className="flex items-center gap-2 text-sm font-semibold text-mark-deep">
            <IconAlert className="h-4 w-4" /> The pipeline hit an error.
          </p>
          {current.error && <p className="mt-1 text-sm text-ink-soft">{current.error}</p>}
        </motion.div>
      )}

      {loadError && (
        <motion.div
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, ease: EASE_OUT }}
          className="mt-6 rounded-md border border-warn/40 bg-warn/8 px-4 py-3"
        >
          <p className="flex items-center gap-2 text-sm font-semibold text-warn">
            <IconAlert className="h-4 w-4" /> {loadError}
          </p>
          <div className="mt-3 flex gap-2">
            <button type="button" className="btn btn-quiet" onClick={() => setRetryNonce((n) => n + 1)}>
              Keep trying
            </button>
            <button type="button" className="btn btn-quiet" onClick={onBack}>
              Back to upload
            </button>
          </div>
        </motion.div>
      )}

      <p className="mt-6 text-xs text-ink-faint">
        Stages update as the pipeline reports them — transcribe, then frames, then the Strands
        Agent, then the recipe.
      </p>
    </main>
  )
}

function StatusGlyph({ status }: { status: StageStatus }) {
  // Keyed by status: every flip (pending → active → done) pops in from the
  // current frame with a critically damped spring instead of cutting.
  return (
    <motion.span
      key={status}
      initial={{ scale: 0.7, opacity: 0 }}
      animate={{ scale: 1, opacity: 1 }}
      transition={SPRING_SNAPPY}
      className="block h-6 w-6"
    >
      {status === 'done' ? (
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-ink text-blade">
          <IconCheck className="h-3.5 w-3.5" />
        </span>
      ) : status === 'error' ? (
        <span className="flex h-6 w-6 items-center justify-center rounded-full bg-mark-deep text-blade">
          <IconX className="h-3.5 w-3.5" />
        </span>
      ) : status === 'active' ? (
        <span className="relative block h-6 w-6 rounded-full border-[1.5px] border-mark">
          <span className="absolute inset-0 m-auto h-2 w-2 animate-pulse rounded-full bg-mark" />
        </span>
      ) : (
        <span className="block h-6 w-6 rounded-full border-[1.5px] border-seam" />
      )}
    </motion.span>
  )
}