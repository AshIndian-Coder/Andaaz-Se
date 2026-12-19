# Recipe API contract — what the backend must implement

The frontend talks to a backend through one typed interface: `RecipeApi` in
[`types.ts`](./types.ts). Two implementations ship:

- **`MockApi`** (default, demo mode) — in-memory, no network. Powers the
  "Load sample result" path and the simulated pipeline so the demo video can be
  recorded before the backend exists.
- **`HttpApi`** — selected automatically when `VITE_API_BASE` is set (e.g.
  `.env.local`: `VITE_API_BASE=https://api.example.com`). Implements the four
  endpoints below.

The frontend sends no credentials today. If the backend requires auth, extend
`HttpApi.send` (and note it here).

## Endpoints

### 0. `POST /jobs/upload-url` — presigned S3 upload

Lambda caps request bodies at 6 MB, so the clip never passes through the API.

- Request: `application/json` → `{ "fileName": "dadi-chai.mp4", "contentType": "video/mp4", "fileSize": 8421352 }`
- Response: `201` → `{ "uploadUrl": "https://…presigned PUT…", "s3Key": "clips/…", "expiresIn": 900 }`
- The browser then `PUT`s the file bytes straight to `uploadUrl` with the same
  `content-type`, and passes `s3Key` to endpoint 1.

### 1. `POST /jobs` — start a pipeline job

- Request: `application/json` → `{ "s3Key": "clips/…", "fileName": "dadi-chai.mp4", "fileSize": 8421352 }`
  (`s3Key` must be an uploaded clip key from endpoint 0).
- Response: `201` → `{ "jobId": "… " }`
- Backend behavior (informational): the clip is already in S3; the backend
  kicks off transcription. The frontend immediately polls `GET /jobs/{jobId}`.

### 2. `GET /jobs/{jobId}` — poll job state

- Response: `200` → `Job`:

```jsonc
{
  "id": "…",
  "fileName": "dadi-chai.mp4",
  "fileSize": 8421352,
  "status": "running",            // "running" | "done" | "error"
  "stages": [                      // fixed ids and order:
    { "id": "transcribe", "label": "Transcribe",        "status": "done",    "progress": 1,   "detail": "…" },
    { "id": "frames",     "label": "Extract cue frames","status": "active",  "progress": 0.4, "detail": "…" },
    { "id": "strands",    "label": "Strands Agent",     "status": "pending", "progress": 0 },
    { "id": "recipe",     "label": "Assemble recipe",   "status": "pending", "progress": 0 }
  ],
  "transcript": [ { "t": 10, "text": "adrak thoda sa…" } ],  // may be absent until transcribe starts
  "recipe": { /* Recipe — required when status is "done" */ },
  "error": "…"                     // may be present when status is "error"
}
```

- `progress` is 0..1 **within** the stage. The frontend polls about every
  600 ms until `status` is not `"running"`, then opens the review screen with
  `recipe`.
- `detail` is one short present-tense line ("Matching gestures to frames…");
  the frontend renders it verbatim under the stage label.
- The four stages map to the team's pipeline (S3 upload → Transcribe →
  frame extraction → Strands Agent → recipe assembly); the frontend does not
  care how they're produced, only that they report in this order.

### 3. `GET /recipes/sample` — the bundled demo recipe

- Response: `200` → `Recipe` (static). Used by "Load sample result" when live.
- The frontend's built-in sample (`sample.ts`) is demonstration data, not a
  real transcription; this endpoint lets the backend serve the real one.

### 4. `POST /recipes` — save a recipe

- Request: `application/json`, body is the full `Recipe` including the user's
  edits (`steps[].text`, `steps[].edited`) and confirmations
  (`steps[].confirmed`).
- Response: `201` → `{ "id": "…" }`

## Shapes

### `Recipe`

| field | type | notes |
| --- | --- | --- |
| `id` | string | stable recipe id |
| `title` | string | |
| `titleHi` | string? | Devanagari title, optional |
| `tagline` | string? | one line under the title |
| `servings` | string | display string, e.g. `"1 cup"` |
| `clipSec` | number? | source clip length in seconds |
| `ingredients` | `Ingredient[]` | |
| `steps` | `RecipeStep[]` | **in clip-time order** |
| `createdAt` | string? | ISO date |

### `RecipeStep`

| field | type | notes |
| --- | --- | --- |
| `id` | string | unique within the recipe |
| `index` | number | 1-based |
| `timeSec` | number | seconds from clip start where the step happens |
| `text` | string | the concrete, measured instruction |
| `dadiSaid` | string? | the vague original words from the clip |
| `measure` | string? | what the agent settled the vague words down to |
| `cueFrame` | `CueFrame?` | evidence frame for the step |
| `confidence` | number | 0..1, agent confidence |
| `needsCheck` | boolean | backend's judgment; drives the "Needs checking" badge unless the user confirms |
| `confirmed` | boolean | human confirmation; `false` from the backend, owned by the frontend during review, sent back on save |
| `edited` | boolean? | true once the user edits the text |

### `CueFrame`

| field | type | notes |
| --- | --- | --- |
| `url` | string | must be fetchable by the browser (S3/CloudFront URL; CORS or public-read as appropriate) |
| `label` | string | short description of what the frame shows |
| `timeSec` | number | clip time of the frame; clicking it seeks the video |

### `TranscriptLine`

| field | type | notes |
| --- | --- | --- |
| `t` | number | seconds from clip start |
| `text` | string | raw utterance, gestures may be parenthesized |

## Errors

Non-2xx responses should carry `{ "error": "short message" }`. The frontend
surfaces the status and the message; `ApiError` carries both.

## CORS

Allow the static host's origin (the S3-served frontend is a different origin)
for all four endpoints and for the browser's presigned `PUT` to S3 (the bucket
CORS rules allow `GET, PUT, HEAD`). The clip never passes through the API.

## Backend limits (reference implementation)

- Presigned upload: up to 500 MB (`MAX_UPLOAD_MB`), clip length up to 30 min
  (`MAX_CLIP_SEC`); longer clips are rejected with `400 {"error": …}` or a job
  `status: "error"` with a readable message.
- Accepted media: anything ffmpeg can decode on the backend (MP4, MOV, WEBM,
  MKV, AVI, audio-only files skip frame extraction).
- A job that stops heartbeating for 240 s is marked `error` on the next poll
  instead of staying `running` forever.