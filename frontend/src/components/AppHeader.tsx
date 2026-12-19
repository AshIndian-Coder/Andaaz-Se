export type Stage = 'upload' | 'processing' | 'review'

const TRAIL: { id: Stage; label: string }[] = [
  { id: 'upload', label: 'Upload' },
  { id: 'processing', label: 'Process' },
  { id: 'review', label: 'Review' },
]

interface Props {
  stage: Stage
  /** When set, the wordmark becomes a way home (used outside the upload screen). */
  onHome?: () => void
}

/**
 * Slim translucent header in the Vesper language: the wordmark, a three-stop
 * trail where the current stage is a liquid-metal pill, and nothing else.
 */
export function AppHeader({ stage, onHome }: Props) {
  return (
    <header
      className="sticky top-0 z-30 border-b border-seam bg-blade/80 backdrop-blur-md"
      style={{ paddingTop: 'env(safe-area-inset-top, 0px)' }}
    >
      <div className="mx-auto flex h-15 max-w-6xl items-center justify-between gap-4 px-4 sm:px-6">
        {onHome ? (
          <button
            type="button"
            onClick={onHome}
            className="flex cursor-pointer items-baseline rounded-sm text-left transition-transform duration-100 ease-out active:scale-[0.97]"
            title="Back to the upload screen"
          >
            <Wordmark />
          </button>
        ) : (
          <Wordmark />
        )}

        <nav aria-label="Progress" className="hidden items-center gap-2 sm:flex">
          {TRAIL.map((stop) => {
            const current = stop.id === stage
            return (
              <span
                key={stop.id}
                aria-current={current ? 'step' : undefined}
                className={current ? 'nav-pill' : 'px-2 text-sm text-ink-faint'}
              >
                {stop.label}
              </span>
            )
          })}
        </nav>
      </div>
    </header>
  )
}

function Wordmark() {
  return (
    <span className="flex items-baseline gap-1.5">
      <span className="font-display text-xl font-semibold tracking-[-0.03em] text-white">Andaaz</span>
      <span className="font-display text-xl font-normal tracking-[-0.03em] text-ink-soft">Se</span>
    </span>
  )
}
