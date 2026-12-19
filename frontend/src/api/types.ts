/**
 * The contract between the frontend and whatever sits behind it.
 *
 * Until `VITE_API_BASE` is set the app runs on `MockApi` (demo mode, no
 * network). With it set, `HttpApi` talks to the real backend over the
 * endpoints documented in `src/api/README.md`. Both implement `RecipeApi`.
 */

/** Fixed pipeline stage ids, in order: transcribe → frames → strands → recipe. */
export type StageId = 'transcribe' | 'frames' | 'strands' | 'recipe'

export type StageStatus = 'pending' | 'active' | 'done' | 'error'

export interface PipelineStage {
  id: StageId
  /** Human label, e.g. "Transcribe". The frontend may render its own, but the backend's wins. */
  label: string
  status: StageStatus
  /** 0..1 within this stage. */
  progress: number
  /** One short line describing what the stage is doing right now. */
  detail?: string
}

/** A raw utterance from the clip, with its timestamp in seconds. */
export interface TranscriptLine {
  /** Seconds from the start of the clip. */
  t: number
  text: string
}

export type JobStatus = 'running' | 'done' | 'error'

export interface Job {
  id: string
  fileName: string
  fileSize: number
  status: JobStatus
  stages: PipelineStage[]
  /** Fills up during the transcribe stage; the review screen may show it too. */
  transcript?: TranscriptLine[]
  /** Present when status === 'done'. */
  recipe?: Recipe
  /** Present when status === 'error'. */
  error?: string
}

/** A frame pulled from the clip that evidences a step. `url` must be fetchable by the browser. */
export interface CueFrame {
  url: string
  label: string
  /** Seconds from the start of the clip. */
  timeSec: number
}

export interface RecipeStep {
  id: string
  /** 1-based position in the recipe. */
  index: number
  /** Seconds from the start of the clip where this step happens. */
  timeSec: number
  text: string
  /** The vague original words from the clip, e.g. "thoda sa adrak". Optional. */
  dadiSaid?: string
  /** What the Strands agent settled the vague words down to, e.g. "1 tbsp crushed". Optional. */
  measure?: string
  cueFrame?: CueFrame
  /** Agent confidence that this step matches the clip, 0..1. */
  confidence: number
  /** Backend's judgment that a human should check this step. */
  needsCheck: boolean
  /** Human confirmation state; the frontend owns this during review and sends it back on save. */
  confirmed: boolean
  /** True once the user has edited the step text. */
  edited?: boolean
}

export interface Ingredient {
  amount: string
  unit?: string
  name: string
  note?: string
}

export interface Recipe {
  id: string
  title: string
  titleHi?: string
  tagline?: string
  /** Display string, e.g. "1 cup". */
  servings: string
  /** Length of the source clip in seconds, when known. */
  clipSec?: number
  ingredients: Ingredient[]
  /** In clip-time order. */
  steps: RecipeStep[]
  createdAt?: string
}

/** Everything the frontend needs from a backend. */
export interface RecipeApi {
  /** Accept an uploaded clip and start a pipeline job. */
  startJob(input: { file: File }): Promise<Job>
  /** Poll job state; the frontend calls this ~every 600ms until status is not "running". */
  getJob(jobId: string): Promise<Job>
  /** The bundled demo recipe ("Load sample result"). */
  loadSample(): Promise<Recipe>
  /** Persist a recipe with the user's edits and confirmations applied. */
  saveRecipe(recipe: Recipe): Promise<{ id: string }>
}

export class ApiError extends Error {
  readonly status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}