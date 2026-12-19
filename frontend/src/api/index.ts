import { HttpApi } from './httpApi'
import { MockApi } from './mockApi'
import type { RecipeApi } from './types'

export interface ApiHandle {
  api: RecipeApi
  /** true when talking to a real backend (VITE_API_BASE set); false = demo mode. */
  live: boolean
}

/**
 * One entry point for the API. No `VITE_API_BASE` → the typed mock (demo
 * mode), so the app — and the demo video — work before the backend exists.
 */
export function createApi(): ApiHandle {
  const base = import.meta.env.VITE_API_BASE
  if (base && base.trim().length > 0) {
    return { api: new HttpApi(base.trim()), live: true }
  }
  return { api: new MockApi(), live: false }
}

export type { Job, Recipe, RecipeApi, RecipeStep, TranscriptLine } from './types'
export { ApiError } from './types'