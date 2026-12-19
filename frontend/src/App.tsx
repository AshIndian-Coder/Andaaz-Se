import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { createApi } from './api'
import type { Job, Recipe } from './api/types'
import { AppHeader } from './components/AppHeader'
import { ProcessingView } from './components/ProcessingView'
import { ReviewScreen } from './components/ReviewScreen'
import { Toasts } from './components/Toasts'
import { UploadScreen } from './components/UploadScreen'
import { screenVariants } from './lib/motion'
import { useToasts } from './lib/useToasts'

type View = 'upload' | 'processing' | 'review'

/** Flow order — screen transitions travel along it (forward in, back out). */
const ORDER: View[] = ['upload', 'processing', 'review']

/**
 * Andaaz Se — three screens, one flow: the clip goes in (upload), the
 * pipeline works (processing), the measured recipe comes out with its
 * evidence (review). No backend? The typed mock API carries the whole flow,
 * and "Load sample result" jumps straight to a finished recipe.
 */
export default function App() {
  const { api, live } = useMemo(() => createApi(), [])
  // View + travel direction, so AnimatePresence can slide screens along the
  // flow (enter from the right going forward, from the left going back).
  const [[view, direction], setViewState] = useState<[View, number]>(['upload', 0])
  const setView = useCallback((next: View) => {
    setViewState(([current]) => [next, Math.sign(ORDER.indexOf(next) - ORDER.indexOf(current))])
  }, [])
  const [job, setJob] = useState<Job | null>(null)
  const [recipe, setRecipe] = useState<Recipe | null>(null)
  const [videoUrl, setVideoUrl] = useState<string | null>(null)
  const [sampleLoaded, setSampleLoaded] = useState(false)
  const [busy, setBusy] = useState(false)
  const { toasts, push, dismiss } = useToasts()

  // The smoke clip is ambient motion: freeze it on a frame that shows smoke
  // for anyone who asked the OS for reduced motion. The clip opens on a black
  // frame, so parking at t=0 would read as "no background at all".
  const SMOKE_POSTER_TIME = 4
  const smokeRef = useRef<HTMLVideoElement>(null)
  useEffect(() => {
    const media = window.matchMedia('(prefers-reduced-motion: reduce)')
    const apply = () => {
      const video = smokeRef.current
      if (!video) return
      if (media.matches) {
        const park = () => {
          video.currentTime = SMOKE_POSTER_TIME
          video.pause()
        }
        if (video.readyState >= 1) park()
        else video.addEventListener('loadedmetadata', park, { once: true })
      } else {
        void video.play().catch(() => {})
      }
    }
    apply()
    media.addEventListener('change', apply)
    return () => media.removeEventListener('change', apply)
  }, [])

  // The clip's object URL is replaced or revoked at the moment it changes,
  // never from an effect cleanup (StrictMode would revoke it on mount).
  const clipUrl = useRef<string | null>(null)
  const setClip = useCallback((url: string | null) => {
    if (clipUrl.current) URL.revokeObjectURL(clipUrl.current)
    clipUrl.current = url
    setVideoUrl(url)
  }, [])

  const handleFile = useCallback(
    async (file: File) => {
      setBusy(true)
      try {
        const started = await api.startJob({ file })
        setJob(started)
        setClip(URL.createObjectURL(file))
        setSampleLoaded(false)
        setView('processing')
      } catch (e) {
        push(
          e instanceof Error ? `Upload failed — ${e.message}` : 'Upload failed. Try again.',
          'error',
        )
      } finally {
        setBusy(false)
      }
    },
    [api, push, setClip, setView],
  )

  const handleSample = useCallback(async () => {
    setBusy(true)
    try {
      const sample = await api.loadSample()
      setRecipe(sample)
      setClip(null)
      setSampleLoaded(true)
      setView('review')
    } catch (e) {
      push(e instanceof Error ? `Couldn't load the sample — ${e.message}` : "Couldn't load the sample.", 'error')
    } finally {
      setBusy(false)
    }
  }, [api, push, setClip, setView])

  const openRecipe = useCallback(
    (finished: Job) => {
      if (!finished.recipe) return
      setRecipe(finished.recipe)
      setView('review')
    },
    [setView],
  )

  const backToUpload = useCallback(() => {
    setView('upload')
    setJob(null)
    setRecipe(null)
    setClip(null)
    setSampleLoaded(false)
  }, [setClip, setView])

  // Deep links for demos and QA (documented in README.md):
  //   /?demo=sample   → the review screen with the bundled sample recipe
  //   /?demo=pipeline → the processing screen, running a simulated job
  // Guarded against StrictMode's double effect.
  const demoDeepLinkFired = useRef(false)
  useEffect(() => {
    if (demoDeepLinkFired.current) return
    demoDeepLinkFired.current = true
    const demo = new URLSearchParams(window.location.search).get('demo')
    if (demo === 'sample') {
      void (async () => {
        await handleSample()
      })()
    } else if (demo === 'pipeline') {
      void (async () => {
        // A synthetic clip: enough bytes for an honest size readout, no playable video.
        const file = new File([new Uint8Array(8421352)], 'dadi-adrak-chai.mp4', { type: 'video/mp4' })
        const started = await api.startJob({ file })
        setJob(started)
        setSampleLoaded(false)
        setView('processing')
      })()
    }
  }, [handleSample, api, setView])

  return (
    <div className="relative flex min-h-dvh flex-col">
      {/* Vesper layer stack: white-smoke background behind, paper grain above. */}
      <div className="smoke-layer" aria-hidden="true">
        <video ref={smokeRef} autoPlay muted loop playsInline preload="auto">
          <source
            src="https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260818_072341_50851634-bbc3-4c33-9acc-7647d4db44aa.mp4"
            type="video/mp4"
          />
        </video>
      </div>
      <div className="grain-overlay" aria-hidden="true" />

      <div className="relative z-[1] flex min-h-dvh flex-col">
        <AppHeader stage={view} onHome={view === 'upload' ? undefined : backToUpload} />

        <div className="flex-1">
        <AnimatePresence mode="wait" initial={false} custom={direction}>
          <motion.div
            key={view}
            custom={direction}
            variants={screenVariants}
            initial="enter"
            animate="center"
            exit="exit"
          >
            {view === 'upload' && (
              <UploadScreen onFile={handleFile} onSample={handleSample} sampleBusy={busy} pushToast={push} />
            )}
            {view === 'processing' && job && (
              <ProcessingView job={job} api={api} onOpenRecipe={openRecipe} onBack={backToUpload} />
            )}
            {view === 'review' && recipe && (
              <ReviewScreen
                recipe={recipe}
                api={api}
                videoUrl={videoUrl}
                demo={!live}
                sampleLoaded={sampleLoaded}
                onNewClip={backToUpload}
                pushToast={push}
              />
            )}
          </motion.div>
        </AnimatePresence>
      </div>

        <StatsFooter />

        <Toasts toasts={toasts} onDismiss={dismiss} />
      </div>
    </div>
  )
}

/** The Vesper readout: three stats, one line each, white ticks on black. */
function StatsFooter() {
  return (
    <footer className="stats-row">
      <span className="stat">
        <svg className="h-5 w-5 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          {/* stopwatch: every step pinned to its moment in the clip */}
          <circle cx="12" cy="13" r="8.2" stroke="#e8e8e8" strokeWidth="1.8" />
          <path d="M12 13V8.6" stroke="#ffffff" strokeWidth="1.8" strokeLinecap="round" />
          <path d="M9.6 2.8h4.8" stroke="#e8e8e8" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
        <span>4 stages — transcribe · frames · agent · recipe</span>
      </span>

      <span className="stat">
        <svg className="h-5 w-5 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          {/* tape measure: the vague words, read out to a measure */}
          <rect x="2.5" y="7" width="19" height="10" rx="2.5" stroke="#e8e8e8" strokeWidth="1.6" />
          <path
            d="M6.5 7v3M10.5 7v4.5M14.5 7v3M18.5 7v4.5"
            stroke="#9a9a9a"
            strokeWidth="1.2"
            strokeLinecap="round"
          />
          <rect x="17.6" y="13.4" width="2.8" height="2.8" rx="0.8" fill="#ffffff" />
        </svg>
        <span>
          <span lang="hi">“thoda sa”</span> → <strong className="font-semibold text-white">1 cup</strong> @ 00:47
        </span>
      </span>

      <span className="stat">
        <svg className="h-5 w-5 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          {/* the white index mark on a confirmed step */}
          <circle cx="12" cy="12" r="9" stroke="#e8e8e8" strokeWidth="1.8" />
          <path
            d="M7.6 12.4l3 3 5.8-6.6"
            stroke="#ffffff"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
        <span>evidence on every step</span>
      </span>
    </footer>
  )
}