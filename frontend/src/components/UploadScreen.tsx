import { useRef, useState } from 'react'
import type { DragEvent, ChangeEvent } from 'react'
import { motion } from 'motion/react'
import { SPRING_SNAPPY, fadeItem, staggerContainer } from '../lib/motion'
import { IconUpload } from './icons'

const PIPELINE = ['Upload', 'Transcribe', 'Frames', 'Strands Agent', 'Recipe']

interface Props {
  onFile: (file: File) => void
  onSample: () => void
  sampleBusy: boolean
  pushToast: (text: string, tone?: 'plain' | 'error') => void
}

/**
 * Screen 1 — the clip goes in. One drop zone, one honest hint about clip
 * length, and the demo door ("Load sample result") clearly marked as demo.
 */
export function UploadScreen({ onFile, onSample, sampleBusy, pushToast }: Props) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragOver, setDragOver] = useState(false)

  const accept = (file: File | undefined) => {
    if (!file) return
    // Some platforms report an empty MIME type for valid clips, so fall back
    // to the extension before turning a real video away.
    const looksLikeVideo =
      file.type.startsWith('video/') || /\.(mp4|mov|webm|m4v|mkv|avi)$/i.test(file.name)
    if (!looksLikeVideo) {
      pushToast(`"${file.name}" isn't a video — try MP4, MOV, WEBM or MKV.`, 'error')
      return
    }
    onFile(file)
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragOver(false)
    accept(e.dataTransfer.files?.[0])
  }

  const onBrowse = (_e: ChangeEvent<HTMLInputElement>) => {
    accept(inputRef.current?.files?.[0])
    if (inputRef.current) inputRef.current.value = ''
  }

  return (
    <motion.main
      variants={staggerContainer}
      initial="hidden"
      animate="show"
      className="mx-auto max-w-2xl px-4 py-14 sm:px-6 sm:py-20"
    >
      <motion.div variants={fadeItem} className="mb-[22px]">
        <span
          className="inline-flex items-center gap-2 rounded-[5px] px-[15px] py-[9px] text-[12.5px] font-normal tracking-[-0.01em] text-[#f2f2f2]"
          style={{ background: 'linear-gradient(90deg, #7d7d7d 0%, #2a2a2a 52%, #0a0a0a 100%)' }}
        >
          <svg
            className="h-[18px] w-4"
            viewBox="0 0 24 24"
            fill="white"
            aria-hidden="true"
            style={{ filter: 'drop-shadow(0 0 3px rgba(255,255,255,0.45))' }}
          >
            <path d="M12 2.6C12.55 2.6 12.88 3.15 13.08 4.7c.62 4.7 1.52 5.6 6.22 6.22 1.55.2 2.1.53 2.1 1.08s-.55.88-2.1 1.08c-4.7.62-5.6 1.52-6.22 6.22-.2 1.55-.53 2.1-1.08 2.1s-.88-.55-1.08-2.1c-.62-4.7-1.52-5.6-6.22-6.22C3.15 12.88 2.6 12.55 2.6 12s.55-.88 2.1-1.08c4.7-.62 5.6-1.52 6.22-6.22C11.12 3.15 11.45 2.6 12 2.6Z" />
          </svg>
          Measured recipes from family clips
        </span>
      </motion.div>

      <motion.h1
        variants={fadeItem}
        className="text-balance font-display text-4xl font-medium leading-[1.12] tracking-[-0.045em] text-white sm:text-5xl"
      >
        Dadi's clip goes in. A{' '}
        <em className="font-serif text-[1.08em] font-normal italic tracking-[-0.03em] text-ink-soft">
          measured recipe
        </em>{' '}
        comes out.
      </motion.h1>
      <motion.p variants={fadeItem} className="mt-4 max-w-[52ch] text-lg leading-relaxed text-ink-soft">
        Upload the cooking video. The pipeline transcribes every word, matches each gesture to a
        frame, and hands back a recipe with evidence on every step.
      </motion.p>

      <motion.div variants={fadeItem}>
        <motion.div
          animate={{ scale: dragOver ? 1.015 : 1 }}
          transition={SPRING_SNAPPY}
          role="presentation"
          onClick={() => inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault()
            setDragOver(true)
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
          className={`mt-10 cursor-pointer rounded-lg border-[1.5px] p-10 text-center transition-colors duration-150 ${
            dragOver ? 'border-mark bg-raise' : 'border-seam bg-panel hover:border-ink-faint'
          }`}
        >
          <motion.span
            animate={{ y: dragOver ? -4 : 0, scale: dragOver ? 1.08 : 1 }}
            transition={SPRING_SNAPPY}
            className="mx-auto block w-fit"
          >
            <IconUpload className={`h-10 w-10 ${dragOver ? 'text-mark' : 'text-ink-faint'}`} />
          </motion.span>
        <p className="mt-4 font-display text-xl font-semibold text-ink">
          {dragOver ? 'Let go — it goes in the kadhai' : 'Drop the clip here'}
        </p>
        <p className="mt-1 text-sm text-ink-soft">
          MP4, MOV, WEBM or MKV · 30–90 seconds is plenty · longer clips work too (up to 30 min)
        </p>
        <button
          type="button"
          className="btn btn-ink mt-6"
          onClick={(e) => {
            e.stopPropagation()
            inputRef.current?.click()
          }}
        >
          Browse files
        </button>
        <input
          ref={inputRef}
          type="file"
          accept="video/*,.mkv,.avi,.mov,.m4v"
          className="hidden"
          onChange={onBrowse}
            aria-label="Choose a cooking video"
          />
        </motion.div>
      </motion.div>

      <motion.ol
        variants={fadeItem}
        className="mt-8 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-ink-faint"
        aria-label="What happens after upload"
      >
        {PIPELINE.map((stage, i) => (
          <li key={stage} className="flex items-center gap-2">
            {i > 0 && (
              <span aria-hidden="true" className="text-seam">
                →
              </span>
            )}
            {stage}
          </li>
        ))}
      </motion.ol>

      <motion.div variants={fadeItem} className="mt-12 border-t border-seam pt-8">
        <p className="font-display text-lg font-semibold text-ink">No clip handy?</p>
        <p className="mt-1 max-w-[56ch] text-sm leading-relaxed text-ink-soft">
          Load a finished sample result — demo data, straight to the review screen. Useful for a
          first look, and for recording the demo before the pipeline is wired up.
        </p>
        <button type="button" className="btn btn-quiet mt-4" onClick={onSample} disabled={sampleBusy}>
          {sampleBusy ? 'Loading sample…' : 'Load sample result'}
        </button>
      </motion.div>
    </motion.main>
  )
}