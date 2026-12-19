import { cloneSample } from './sample'
import { ApiError } from './types'
import type { Job, Recipe, RecipeApi, StageId, StageStatus, TranscriptLine } from './types'

/**
 * The demo-mode API. No network, no backend: a job's stage progress is derived
 * from elapsed time, so `getJob` is a pure read and polling stays cheap.
 * The recipe a mock job "produces" is the bundled sample — labeled demo data.
 */

interface StageSpec {
  id: StageId
  label: string
  /** Seconds from job start. */
  start: number
  end: number
}

const STAGES: StageSpec[] = [
  { id: 'transcribe', label: 'Transcribe', start: 0, end: 4.2 },
  { id: 'frames', label: 'Extract cue frames', start: 4.2, end: 6.8 },
  { id: 'strands', label: 'Strands Agent', start: 6.8, end: 10.4 },
  { id: 'recipe', label: 'Assemble recipe', start: 10.4, end: 12.2 },
]

const TOTAL_SEC = 12.2

const DETAIL: Record<StageId, string[]> = {
  transcribe: [
    'Uploading the clip…',
    'Listening to the audio track…',
    "Transcribing dadi's voice…",
    'Timestamping utterances…',
  ],
  frames: [
    'Scanning for action changes…',
    'Picking candidate frames…',
    'Matching gestures to frames…',
  ],
  strands: [
    'Reading the transcript against the frames…',
    'Measuring "thoda sa" against the gesture…',
    'Writing concrete steps…',
  ],
  recipe: [
    'Ordering the steps…',
    'Checking the quantities…',
    'Attaching cue frames and evidence…',
  ],
}

const TRANSCRIPT: { revealAt: number; line: TranscriptLine }[] = [
  { revealAt: 0.7, line: { t: 0, text: 'pahle thoda sa paani daala…' } },
  { revealAt: 1.3, line: { t: 10, text: 'adrak thoda sa (pinches the air, shows the amount with fingers)' } },
  { revealAt: 1.9, line: { t: 24, text: 'dekhna, jab pehla bubbla uthe…' } },
  { revealAt: 2.5, line: { t: 40, text: 'patti chun-chun ke — bas itni si' } },
  { revealAt: 3.1, line: { t: 58, text: 'cheeni mutthi bhar… nahi, thodi kam' } },
  { revealAt: 3.7, line: { t: 70, text: 'bas, ab cup mein strain karo' } },
]

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

interface MockJobRecord {
  fileName: string
  fileSize: number
  /** performance.now() at job start. */
  t0: number
}

export class MockApi implements RecipeApi {
  private jobs = new Map<string, MockJobRecord>()

  async startJob({ file }: { file: File }): Promise<Job> {
    const id = `job_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`
    this.jobs.set(id, { fileName: file.name, fileSize: file.size, t0: performance.now() })
    return this.buildJob(id)
  }

  async getJob(jobId: string): Promise<Job> {
    if (!this.jobs.has(jobId)) throw new ApiError(`Unknown job "${jobId}".`, 404)
    return this.buildJob(jobId)
  }

  async loadSample(): Promise<Recipe> {
    await sleep(400)
    return cloneSample()
  }

  async saveRecipe(recipe: Recipe): Promise<{ id: string }> {
    await sleep(500)
    const id = recipe.id || `r_${Date.now().toString(36)}`
    try {
      // Best-effort local trace of what was saved; the API contract is the
      // source of truth, and private-browsing modes can refuse localStorage.
      const key = 'andaaz-se.saved.v1'
      const raw = localStorage.getItem(key)
      const list: { id: string; savedAt: string }[] = raw ? JSON.parse(raw) : []
      list.unshift({ id, savedAt: new Date().toISOString() })
      localStorage.setItem(key, JSON.stringify(list.slice(0, 20)))
    } catch {
      // Saving is confirmed by this method resolving; never fail the save over it.
    }
    return { id }
  }

  private buildJob(jobId: string): Job {
    const rec = this.jobs.get(jobId)
    if (!rec) throw new ApiError(`Unknown job "${jobId}".`, 404)

    const elapsed = (performance.now() - rec.t0) / 1000
    const done = elapsed >= TOTAL_SEC

    const stages = STAGES.map((spec) => {
      let status: StageStatus = 'pending'
      let progress = 0
      if (elapsed >= spec.end) {
        status = 'done'
        progress = 1
      } else if (elapsed >= spec.start) {
        status = 'active'
        progress = (elapsed - spec.start) / (spec.end - spec.start)
      }
      const details = DETAIL[spec.id]
      const detail =
        status === 'pending'
          ? undefined
          : status === 'done'
            ? details[details.length - 1]
            : details[Math.min(details.length - 1, Math.floor(progress * details.length))]
      return { id: spec.id, label: spec.label, status, progress, detail }
    })

    const transcript = TRANSCRIPT.filter((entry) => elapsed >= entry.revealAt).map((entry) => entry.line)

    return {
      id: jobId,
      fileName: rec.fileName,
      fileSize: rec.fileSize,
      status: done ? 'done' : 'running',
      stages,
      transcript,
      recipe: done ? cloneSample() : undefined,
    }
  }
}