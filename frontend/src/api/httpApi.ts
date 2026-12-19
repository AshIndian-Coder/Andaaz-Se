import { ApiError } from './types'
import type { Job, Recipe, RecipeApi } from './types'

/**
 * The real-backend client. Endpoints and payload shapes are contracted in
 * `src/api/README.md`. Selected automatically when `VITE_API_BASE` is set.
 */
export class HttpApi implements RecipeApi {
  private baseUrl: string

  constructor(base: string) {
    this.baseUrl = base.replace(/\/+$/, '')
  }

  async startJob({ file }: { file: File }): Promise<Job> {
    // Clips are too big to proxy through Lambda (6 MB Function URL cap), so
    // the browser PUTs straight to S3 with a presigned URL, then asks the
    // backend to run the pipeline on that key.
    const contentType = file.type || 'video/mp4'
    const signRes = await this.send('/jobs/upload-url', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ fileName: file.name, contentType, fileSize: file.size }),
    })
    const { uploadUrl, s3Key } = (await signRes.json()) as { uploadUrl: string; s3Key: string }

    let put: Response
    try {
      put = await fetch(uploadUrl, {
        method: 'PUT',
        headers: { 'content-type': contentType },
        body: file,
      })
    } catch {
      throw new ApiError('Could not upload the clip to storage. Check your connection and try again.')
    }
    if (!put.ok) {
      throw new ApiError(`Could not upload the clip to storage (${put.status}).`)
    }

    const created = await this.send('/jobs', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ s3Key, fileName: file.name, fileSize: file.size }),
    })
    const { jobId } = (await created.json()) as { jobId: string }
    return this.getJob(jobId)
  }

  async getJob(jobId: string): Promise<Job> {
    const res = await this.send(`/jobs/${encodeURIComponent(jobId)}`)
    return (await res.json()) as Job
  }

  async loadSample(): Promise<Recipe> {
    const res = await this.send('/recipes/sample')
    return (await res.json()) as Recipe
  }

  async saveRecipe(recipe: Recipe): Promise<{ id: string }> {
    const res = await this.send('/recipes', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(recipe),
    })
    return (await res.json()) as { id: string }
  }

  private async send(path: string, init?: RequestInit): Promise<Response> {
    let res: Response
    try {
      res = await fetch(`${this.baseUrl}${path}`, init)
    } catch {
      throw new ApiError('Could not reach the recipe API. Check your connection and VITE_API_BASE.')
    }
    if (!res.ok) {
      let detail = ''
      try {
        const body = (await res.json()) as { error?: string }
        detail = body.error ? ` ${body.error}` : ''
      } catch {
        // A non-JSON error body is fine; the status still tells the story.
      }
      throw new ApiError(`The request failed (${res.status}).${detail}`, res.status)
    }
    return res
  }
}