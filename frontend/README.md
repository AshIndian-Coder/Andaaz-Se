# Andaaz Se — frontend

React + Vite + TypeScript + Tailwind CSS. Three screens, one flow:

1. **Upload** — drop dadi's cooking clip in (or "Load sample result" for demo mode).
2. **Processing** — the pipeline at work: Transcribe → frames → Strands Agent → recipe, with live stage progress and transcript lines as they're transcribed.
3. **Review** — the final recipe with per-step evidence: clip timestamp, cue frame, agent confidence, "Needs checking" badges, and edit/confirm on every step. The recipe saves from here.

## Run it

```bash
npm install
npm run dev        # local dev server
npm run build      # type-check + production build into dist/
npm run preview    # serve the production build
npm run lint       # oxlint
```

## Demo mode (no backend needed)

The app ships with a typed mock API (`src/api/`). With no `VITE_API_BASE` set it
runs entirely on the mock: uploads simulate the pipeline for ~12 seconds and
"Load sample result" jumps straight to a finished recipe with mock evidence
(labeled demo data). This is what the demo video is recorded against.

### Demo deep links

Handy for QA and for recording the demo video without clicking through:

- `/?demo=sample` → straight to the review screen with the bundled sample recipe
- `/?demo=pipeline` → the processing screen, running a simulated 12-second job
  (which then opens the review screen on its own)

## Connect the real backend

Set `VITE_API_BASE` (e.g. in `.env.local`) and the app switches to `HttpApi`
against the endpoints documented in [`src/api/README.md`](./src/api/README.md) —
that document is the contract the backend must implement:

- `POST /jobs` (multipart, field `video`) → `{ jobId }`
- `GET /jobs/{jobId}` → `Job` with stage progress (polled ~every 600 ms)
- `GET /recipes/sample` → `Recipe`
- `POST /recipes` → `{ id }`

## Layout

```
src/
  api/            typed contract: types.ts, mockApi.ts, httpApi.ts, sample.ts,
                  frames.ts (mock cue-frame SVGs), README.md (endpoint contract)
  components/     AppHeader, UploadScreen, ProcessingView, ReviewScreen,
                  StepCard, Toasts, icons.tsx (drawn icon set)
  lib/            format.ts (time/bytes/percent), useToasts.ts
  index.css       design tokens (the tailor's-tape world), fonts, base styles
public/
  fonts/          self-hosted Khand + Mukta (latin, latin-ext, devanagari)
```

`dist/` after `npm run build` is a plain static bundle — any static host (S3
included) can serve it.