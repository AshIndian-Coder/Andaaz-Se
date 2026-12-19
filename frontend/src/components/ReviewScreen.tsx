import { useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import type { Recipe, RecipeApi } from '../api/types'
import { fmtTime } from '../lib/format'
import { EASE_OUT, SPRING_SNAPPY, staggerContainer } from '../lib/motion'
import { IconAlert, IconCheck } from './icons'
import { StepCard } from './StepCard'

interface Props {
  recipe: Recipe
  api: RecipeApi
  /** Object URL of the uploaded clip, when the review came from a real upload. */
  videoUrl: string | null
  /** Demo mode: the recipe is mocked sample data. */
  demo: boolean
  /** True when the user came in through "Load sample result". */
  sampleLoaded: boolean
  onNewClip: () => void
  pushToast: (text: string, tone?: 'plain' | 'error') => void
}

/**
 * Screen 3 — the payoff. The recipe in written form beside the clip, every
 * step carrying its evidence (timestamp, cue frame, confidence), the work of
 * review (edit, confirm) in plain sight, and the save at the top where the
 * decision lives.
 */
export function ReviewScreen({ recipe, api, videoUrl, demo, sampleLoaded, onNewClip, pushToast }: Props) {
  const [draft, setDraft] = useState<Recipe>(recipe)
  const [loadedRecipe, setLoadedRecipe] = useState<Recipe>(recipe)
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [activeStep, setActiveStep] = useState(-1)
  const videoRef = useRef<HTMLVideoElement | null>(null)

  // If a different recipe arrives while mounted (loading a new sample, say),
  // adopt it as the working draft. Adjusted during render — no effect, no
  // cascading re-render.
  if (loadedRecipe !== recipe) {
    setLoadedRecipe(recipe)
    setDraft(recipe)
    setSaveState('idle')
    setActiveStep(-1)
  }

  const needsCount = useMemo(
    () => draft.steps.filter((s) => s.needsCheck && !s.confirmed).length,
    [draft],
  )

  const seek = (t: number) => {
    const v = videoRef.current
    if (!v) return
    v.currentTime = t
    void v.play().catch(() => undefined)
  }

  const onTimeUpdate = () => {
    const v = videoRef.current
    if (!v) return
    const ct = v.currentTime
    let idx = -1
    for (let i = 0; i < draft.steps.length; i++) {
      if (ct >= draft.steps[i].timeSec) idx = i
    }
    setActiveStep(idx)
  }

  const toggleConfirm = (id: string) => {
    setSaveState('idle')
    setDraft((d) => ({
      ...d,
      steps: d.steps.map((s) => (s.id === id ? { ...s, confirmed: !s.confirmed } : s)),
    }))
  }

  const confirmAll = () => {
    setSaveState('idle')
    setDraft((d) => ({
      ...d,
      steps: d.steps.map((s) => (s.needsCheck ? { ...s, confirmed: true } : s)),
    }))
    pushToast('All flagged steps confirmed.')
  }

  const editText = (id: string, text: string) => {
    setSaveState('idle')
    setDraft((d) => ({
      ...d,
      steps: d.steps.map((s) => (s.id === id ? { ...s, text, edited: true } : s)),
    }))
    pushToast('Step updated.')
  }

  const save = async () => {
    setSaveState('saving')
    try {
      await api.saveRecipe(draft)
      setSaveState('saved')
      pushToast('Recipe saved.')
    } catch (e) {
      setSaveState('idle')
      pushToast(e instanceof Error ? e.message : 'Saving failed. Try again.', 'error')
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      {(demo || sampleLoaded) && (
        <div className="mb-6 flex items-start gap-3 rounded-md border border-warn/40 bg-warn/8 px-4 py-3 text-sm leading-relaxed text-warn">
          <IconAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <p>
            {sampleLoaded
              ? 'Sample result — demo data, not a real transcription. The shape is exactly what the pipeline returns.'
              : 'Demo mode — the recipe below is mocked sample data. Set VITE_API_BASE to connect the real pipeline.'}
          </p>
        </div>
      )}

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-balance font-display text-3xl font-medium leading-tight tracking-[-0.03em] text-white sm:text-4xl">
            {draft.title}
          </h1>
          {draft.titleHi && (
            <p lang="hi" className="mt-0.5 text-lg font-semibold text-ink-soft">
              {draft.titleHi}
            </p>
          )}
          {draft.tagline && (
            <p className="mt-2 max-w-[60ch] leading-relaxed text-ink-soft">{draft.tagline}</p>
          )}
          <dl className="mt-4 flex flex-wrap gap-x-7 gap-y-2">
            <Meta label="Serves" value={draft.servings} />
            {draft.clipSec != null && <Meta label="Clip" value={fmtTime(draft.clipSec)} />}
            <Meta label="Steps" value={String(draft.steps.length)} />
            <Meta
              label="To check"
              value={needsCount === 0 ? 'None' : String(needsCount)}
              tone={needsCount === 0 ? 'kept' : 'warn'}
            />
          </dl>
        </div>

        <div className="flex shrink-0 gap-2">
          <button type="button" className="btn btn-quiet" onClick={onNewClip}>
            New clip
          </button>
          <AnimatePresence mode="wait" initial={false}>
            {saveState === 'saved' ? (
              <motion.span
                key="saved"
                initial={{ opacity: 0, scale: 0.94, y: 2 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.96, transition: { duration: 0.12, ease: EASE_OUT } }}
                transition={SPRING_SNAPPY}
                className="btn btn-kept"
              >
                <IconCheck className="h-4 w-4" />
                Saved
              </motion.span>
            ) : (
              <motion.button
                key="save"
                type="button"
                className="btn btn-ink"
                onClick={() => void save()}
                disabled={saveState === 'saving'}
                initial={{ opacity: 0, scale: 0.96 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.96, transition: { duration: 0.12, ease: EASE_OUT } }}
                whileTap={{ scale: 0.97 }}
                transition={{
                  scale: { type: 'spring', bounce: 0, duration: 0.2 },
                  opacity: { duration: 0.15, ease: EASE_OUT },
                }}
              >
                {saveState === 'saving' ? 'Saving…' : 'Save recipe'}
              </motion.button>
            )}
          </AnimatePresence>
        </div>
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,4fr)_minmax(0,6fr)]">
        <div className="space-y-6 lg:sticky lg:top-21 lg:self-start">
          {videoUrl ? (
            <figure>
              <video
                ref={videoRef}
                src={videoUrl}
                controls
                playsInline
                preload="metadata"
                onTimeUpdate={onTimeUpdate}
                className="w-full rounded-md border border-seam bg-black"
              />
              <figcaption className="mt-2 text-xs text-ink-faint">
                The clip as recorded — tap any timestamp to jump there.
              </figcaption>
            </figure>
          ) : (
            <p className="rounded-md border border-seam bg-panel p-4 text-sm leading-relaxed text-ink-faint">
              This result has no clip attached. Upload a real clip to see the evidence play against
              the steps.
            </p>
          )}

          <section aria-labelledby="ingredients-h" className="rounded-md border border-seam bg-panel p-5">
            <h2 id="ingredients-h" className="font-display text-lg font-semibold text-ink">
              Ingredients
            </h2>
            <ul className="mt-2 divide-y divide-seam">
              {draft.ingredients.map((ing, i) => (
                <li key={i} className="flex items-baseline gap-3 py-2 text-[15px]">
                  <span className="w-20 shrink-0 text-right font-display font-semibold tabular-nums text-ink">
                    {ing.amount}
                    {ing.unit ? ` ${ing.unit}` : ''}
                  </span>
                  <span className="text-ink-soft">
                    {ing.name}
                    {ing.note && <span className="text-sm text-ink-faint"> · {ing.note}</span>}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        </div>

        <section aria-labelledby="steps-h">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="steps-h" className="font-display text-xl font-semibold text-ink">
              Steps
            </h2>
            {needsCount > 0 && (
              <button type="button" className="btn btn-quiet min-h-9 px-3 text-xs" onClick={confirmAll}>
                Confirm all {needsCount}
              </button>
            )}
          </div>

          <motion.ol
            key={draft.id}
            variants={staggerContainer}
            initial="hidden"
            animate="show"
            className="tape-ruler mt-3"
          >
            {draft.steps.map((s, i) => (
              <StepCard
                key={s.id}
                step={s}
                isCurrent={i === activeStep}
                hasVideo={Boolean(videoUrl)}
                onSeek={seek}
                onToggleConfirm={toggleConfirm}
                onEditText={editText}
                pushToast={pushToast}
              />
            ))}
          </motion.ol>

          {needsCount > 0 && (
            <p className="mt-4 text-sm text-ink-soft">
              {needsCount} {needsCount === 1 ? 'step' : 'steps'} still need checking — you can save
              now and fix them later.
            </p>
          )}
        </section>
      </div>
    </main>
  )
}

function Meta({ label, value, tone }: { label: string; value: string; tone?: 'warn' | 'kept' }) {
  return (
    <div>
      <dt className="text-xs text-ink-faint">{label}</dt>
      <dd
        className={`font-display text-base font-semibold tabular-nums ${
          tone === 'warn' ? 'text-warn' : tone === 'kept' ? 'text-kept' : 'text-ink'
        }`}
      >
        {value}
      </dd>
    </div>
  )
}