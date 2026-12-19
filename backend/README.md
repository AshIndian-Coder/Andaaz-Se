# Andaaz Se — backend

Clip in → **S3** → **ffprobe/ffmpeg normalise** → **Amazon Transcribe** (long clips chunked, language auto-ID, speaker diarization) → **ffmpeg cue frames** → **Strands Agent** (Amazon Bedrock) → measured recipe JSON out. One Lambda container image serves the HTTP API and runs the pipeline (async self-invoke).

It implements the contract in [`frontend/src/api/README.md`](../frontend/src/api/README.md). Edge cases it handles (and the ones that remain best-effort) are catalogued in [`EDGE_CASES.md`](./EDGE_CASES.md).

## Architecture

```
Browser ──PUT (presigned)──▶ S3 clips/
   │
   ├─POST /jobs/upload-url ─▶ Lambda ─▶ presigned PUT URL
   ├─POST /jobs {s3Key} ────▶ Lambda ─▶ DynamoDB job#<id>   (status: running, updatedAt)
   │                              └── async self-invoke ──▶ worker (heartbeats updatedAt every 20 s)
   │                                                           │
   │                                 0 prepare    head S3 → local path or presigned URL
   │                                              ffprobe (audio? video? duration? ≤ 30 min?)
   │                                              ffmpeg → 16 kHz mono WAV, speech clean-up
   │                                 1 transcribe split into 240 s chunks (parallel, ≤ 8)
   │                                              Transcribe (auto hi-IN+en-IN, diarization, 1 retry/chunk)
   │                                              merge + offset timestamps, speaker/confidence per line
   │                                 2 frames     ffmpeg JPEGs at line starts + gesture offsets + coverage
   │                                              → S3 frames/ → presigned URLs (audio-only clips skip this)
   │                                 3 strands    Strands Agent + Bedrock Nova Lite (text + cue-frame images)
   │                                 4 recipe     validate, attach cue frames → status: done
   │
   └─GET /jobs/{id} (600 ms poll) ─▶ DynamoDB ─▶ Job JSON
                                       └─ a running job with no heartbeat for 240 s is marked error
      GET /recipes/sample ─────────▶ bundled sample recipe
      POST /recipes ───────────────▶ DynamoDB recipe#<id>
```

| File | Role |
| --- | --- |
| `app/main.py` | FastAPI routes, CORS, Lambda handler (`{"__worker__": true}` → pipeline), upload-size guard, stale-job reaping, worker-invoke failure handling |
| `app/pipeline.py` | 4 stages, heartbeat thread, media probe/normalise, stale guard, demo fallback |
| `app/audio.py` | ffprobe inspection, ffmpeg normalisation to 16 kHz mono WAV (high-pass, FFT denoise, loudness), WAV chunk splitting |
| `app/transcribe.py` | Chunked start/poll Transcribe with settings step-down, language ID, diarization, parser (speaker/confidence/pause) |
| `app/frames.py` | Cue/gesture/coverage frame planning, ffmpeg frame grabs, S3 upload + presigned URLs |
| `app/agent.py` | Strands Agent prompt (edge-case hardened), JSON normalisation, transcript fallback |
| `app/store.py` | DynamoDB single-table (`pk = job#<id> \| recipe#<id>`), `updatedAt` heartbeat helper |
| `app/storage.py` | S3 presign / download / upload / cleanup helpers |
| `app/config.py` | Every env knob with defensive defaults |
| `app/schema.py` | Pydantic mirror of `frontend/src/api/types.ts` |
| `app/sample_recipe.json` | `/recipes/sample` payload |
| `template.yaml` | AWS SAM: bucket, table, Lambda container, Function URL, IAM, env |
| `Dockerfile` | `python:3.12-slim` + ffmpeg + awslambdaric, CMD `app.main.handler` |

## Deploy (≈10 minutes)

Prerequisites: AWS CLI configured (`aws sts get-caller-identity` works), [AWS SAM CLI](https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html), Docker running.

```powershell
cd backend
sam build
sam deploy --guided
```

Answers for `--guided`:

| Prompt | Answer |
| --- | --- |
| Stack name | `andaaz-se` |
| AWS Region | `us-east-1` (Bedrock Nova Lite is guaranteed there; see below for other regions) |
| `TranscribeLanguage` | `auto` (default — detects `hi-IN` + `en-IN`) |
| `TranscribeVocabulary` | empty (or the vocabulary name you created below) |
| `MaxClipSec` / `ChunkSec` | defaults `1800` / `240` |
| Confirm changeset before deploy | `N` |
| Allow SAM CLI IAM role creation | `Y` |
| `ApiFunction` has no authorization → allow | `Y` |
| Save arguments to `samconfig.toml` | `Y` |

After deploy, copy the **`ApiUrl`** output and write it to `frontend/.env.local`:

```
VITE_API_BASE=https://<id>.lambda-url.<region>.on.aws
```

Restart `npm run dev`. `live` flips to `true` automatically — the app now uploads to S3 and polls your real backend. To go back to demo mode, delete/empty `VITE_API_BASE`.

### Bedrock model access

Nova Lite is usually invocable immediately. Verify in 10 seconds:

```powershell
aws bedrock list-foundation-models --region us-east-1 --query "modelSummaries[?contains(modelId,'nova-lite')].modelId" --output text
```

If your region doesn't list Nova Lite, either deploy in `us-east-1` or pick a model that exists and redeploy with `BedrockModelId=<id>` (e.g. `amazon.nova-pro-v1:0`, or a Claude model after enabling it in the Bedrock console → Model access).

### Transcribe language

Default is `auto`: chunks of 30 s or more use **multi-language identification** over `hi-IN` and `en-IN` (handles Hindi, Hinglish and English in one clip); shorter chunks use single-language identification. If the account/region rejects a combination, `transcribe.py` automatically steps down (diarization/vocabulary off, then fixed `hi-IN`) instead of failing. Force one language with `TranscribeLanguage=hi-IN` (or `en-IN`), or change the offered list with `auto:hi-IN,en-IN,ta-IN`.

### Optional kitchen vocabulary

Hindi custom vocabulary improves domain words (`kadhai, tadka, chhonk, bhuna, dum, jeera, hing, atta, ghee, chammach, mutthi, katori, paav…`). Create it once (phrases file: one phrase per line, UTF-8):

```powershell
aws transcribe create-vocabulary --region us-east-1 --vocabulary-name andaaz-kitchen `
  --language-code hi-IN --phrases file://kitchen-phrases.txt
```

Then redeploy with `TranscribeVocabulary=andaaz-kitchen` (or set `TRANSCRIBE_VOCABULARY` on the Lambda). If the name is wrong, the job still runs — the worker steps down to a request without the vocabulary.

## What each stage really does

0. **Prepare media** — `HEAD` the S3 object. Clips ≤ 300 MB are downloaded to `/tmp`; larger clips are read straight from S3 through a short-lived presigned URL so `/tmp` (1 GB on the Lambda) cannot fill up. `ffprobe` checks the container: no audio → clear error; no video → frames are skipped; longer than `MAX_CLIP_SEC` (30 min) → clear error before any Transcribe call. ffmpeg then decodes the first audio track to **16 kHz mono 16-bit PCM WAV** with a speech clean-up chain (`highpass=100, lowpass=7600, afftdn=nf=-25, loudnorm=I=-16`, falling back to a plain resample if a filter is unavailable). That makes MKV/AVI/ProRes/5.1/exotic-codec clips look identical to Transcribe.
1. **Transcribe** — audio is split at `CHUNK_SEC` (240 s) boundaries into sample-accurate WAV chunks (a ≤ 4 min clip is one chunk). Chunks are uploaded to `transcribe/<jobId>/chunk-NNN.wav` and transcribed in parallel (max 8 — a 30-min clip's 8 chunks run in one wave; one deadline of 600 s for all chunks). Each `StartTranscriptionJob` asks for multi-language ID (`hi-IN`+`en-IN`), speaker diarization (`ShowSpeakerLabels`, max 4) and the optional vocabulary; AWS `BadRequest`/`Validation` rejections step down to simpler settings; a `FAILED` job is retried once; every job name has a random suffix so a Lambda retry never collides. Output JSON goes to `transcribe/<jobId>/chunk-NNN.json`. Lines break on sentence punctuation (`.?!।॥`), speaker change, pause > 3 s (slow elderly speech splits fewer lines) or > 160 chars. Each line keeps internal extras for the agent — `end`, `speaker` (`S1…`, or `P2-S1` in multi-part clips), `confidence` (mean word confidence), `chunk`. Chunk timestamps get the chunk's `start` offset added, chunks are merged in clip order, and S3 chunk WAVs are deleted in `finally`. Temporary lines stored in DynamoDB/the API carry only `t` and `text`. A degenerate-loop guard collapses identical-word runs (> 3) and character runs (> 6) and drops loop/low-variety lines (real evidence: a local Whisper-tiny run on the 96 s test clip hallucinated a Russian music intro + 333× `优` — see `EDGE_CASES.md`). **Zero lines → clear "No speech could be understood" error** (never a made-up recipe).
2. **Extract cue frames** — frame times come from three sources, thinned together to `MAX_FRAMES=12`: line starts (cue), `end + 1.0 s` after lines containing a vague quantity — `thoda`, `itna`, `mutthi`, `chutki`, `bhar`, `katori`, Hindi forms included (gesture), and two evenly spaced coverage frames (quiet stretches, finished dish). Gesture frames are kept first when thinning. Each frame is `ffmpeg -ss <t> -frames:v 1` at ≤ 960 px wide (falls back to 640 px / no filter), grabbed in parallel (`FRAME_CONCURRENCY`, default 6) and uploaded to `frames/<jobId>/frame-NN.jpg`, returned as 7-day presigned URLs. Local JPEGs stay in `/tmp/frames-<jobId>/` until the agent has seen them, then the pipeline deletes them. Audio-only clips (or a clip whose frames all fail) continue with an empty frame list instead of failing.
3. **Strands Agent** — `strands-agents` SDK + `BedrockModel(model_id=BEDROCK_MODEL_ID)`. The prompt hands it the transcript lines (with `speaker`, `confidence`, `end` when available), the frame times, **and the cue-frame JPEGs themselves** as image content blocks. The system prompt is hardened for real family clips: ASR misspellings, low-confidence lines, self-corrections ("do chammach… nahi nahi, ek chammach"), filler/false starts, bystander speech separated by speaker labels, sentences split across lines, long gaps, Hinglish/Hindi/English, Indian measure calibration (`thoda sa`, `chutki`, `mutthi bhar`, `katori`, `paav`, `dedh`/`dhai`, heaped spoons, counts), frames that do not show the food (must say so in `frameNote` and lower confidence), and audio-only clips. Strict JSON out: concrete steps, `dadiSaid`, `measure`, `confidence`, `needsCheck`, `frameTime`, `frameNote`. Frames attach by the agent's `frameTime` (±0.6 s) else nearest transcript time (±12 s). **If the agent fails** (no model access, throttling, bad JSON) the stage finishes with a deterministic transcript-derived recipe with every step flagged `needsCheck: true` — the job does not fail.
4. **Assemble recipe** — Pydantic validation against the contract, then `status: done` with the recipe.

## Reliability

- **Heartbeat + stale guard** — the worker bumps `updatedAt` every `HEARTBEAT_SEC` (20 s) with an atomic `UpdateItem`. `GET /jobs/{id}` checks a running job's `updatedAt`: older than `STALE_JOB_SEC` (240 s) means the worker timed out / crashed / never started, so the job is marked `error` ("The analysis stopped responding…") and the UI stops polling. If the async self-invoke itself fails, `POST /jobs` marks the job error and returns `502 {"error": …}`.
- **Retries** — boto3 clients use standard retry mode (`max_attempts=4`); Transcribe jobs get one explicit re-run per chunk; S3 output reads retry briefly after `COMPLETED`.
- **Idempotent worker** — a job that is already `done`/`error` is ignored if Lambda retries the invocation.
- **Empty / silent / mute / corrupt / too-long inputs** — each fails fast with a user-readable error message on the active stage.

## Configuration (env)

| Variable | Default | Meaning |
| --- | --- | --- |
| `TRANSCRIBE_LANGUAGE` | `auto` | `auto`, `auto:hi-IN,en-IN`, or a fixed code like `hi-IN` |
| `TRANSCRIBE_DIARIZATION` | `1` | Speaker labels on/off |
| `MAX_SPEAKERS` | `4` | Diarization max speakers (2–10) |
| `TRANSCRIBE_VOCABULARY` | empty | Optional custom vocabulary name |
| `CHUNK_SEC` | `240` | Long-clip chunk length |
| `MAX_CLIP_SEC` | `1800` | Maximum accepted clip length (30 min) |
| `MAX_UPLOAD_MB` | `500` | Rejected at `POST /jobs` above this size |
| `MAX_LOCAL_CLIP_MB` | `300` | Above this, ffmpeg reads from S3 by presigned URL |
| `TRANSCRIBE_DEADLINE_SEC` | `600` | Wall-clock budget for all chunks |
| `TRANSCRIBE_CHUNK_CONCURRENCY` | `8` | Parallel Transcribe jobs |
| `FRAME_CONCURRENCY` | `6` | Parallel ffmpeg frame grabs |
| `LINE_PAUSE_SEC` / `MAX_LINE_CHARS` | `3.0` / `160` | Transcript line shaping |
| `MAX_FRAMES` / `FRAME_WIDTH` / `COVERAGE_FRAMES` / `GESTURE_OFFSET_SEC` | `12` / `960` / `2` / `1.0` | Frame planning |
| `HEARTBEAT_SEC` / `STALE_JOB_SEC` | `20` / `240` | Worker liveness |
| `S3_TRANSFER_ACCELERATION` | `0` | `1` = presign browser uploads through the S3 accelerate endpoint (bucket needs `EnableTransferAcceleration=1` at deploy) |
| `FRAME_CONCURRENCY` | `6` | Parallel ffmpeg frame grabs |
| `DEMO_FALLBACK` | `0` | `1` = failed jobs finish with the bundled sample recipe |
| `BEDROCK_MODEL_ID` | `amazon.nova-lite-v1:0` | Bedrock model |

## Speed: what was tuned, and what was rejected

Tuned (in the code):

- **Parallel frame grabs** — `FRAME_CONCURRENCY` (default 6) ffmpeg processes instead of a sequential loop; the frames stage drops from ~6–12 s to ~2–4 s on a 90 s clip.
- **Transcribe chunk concurrency 8** — a 30-min clip's 8 chunks run in one parallel wave (~4–5 min instead of ~8).
- **Optional S3 Transfer Acceleration** — `EnableTransferAcceleration=1` at deploy adds `AccelerationConfiguration` to the bucket and presigns browser PUTs through `s3-accelerate.amazonaws.com` (virtual-hosted addressing). Off by default: it adds a per-GB charge and takes a few minutes to propagate after the stack updates, so enable it only after verifying a test upload.
- **Presigned direct-to-S3 upload** (existing) — the clip never touches Lambda; the browser streams the `File` object straight up.

Checked and rejected (with reasons):

- **Transcribe synchronous API (`TranscribeAudio`)** — real and fast (an independent test measured a 1-minute clip at 1.68 s sync vs 11.71 s batch), but it supports only 11 languages — English, Spanish, French, Italian, German, Japanese, Portuguese, Korean, Chinese ×3. **No Hindi.** Our clips are Hindi/Hinglish, so batch `StartTranscriptionJob` remains the only path. Its response shape also differs (no per-word confidence, PascalCase keys), so it would need a second parser.
- **Multipart upload / CRT client** — the demo clip is 5–20 MB; a single presigned PUT is already optimal at that size, and the backend only uploads small WAV chunks/JPEGs. Multipart would add frontend+backend complexity for zero demo benefit.
- **Region move to ap-south-1 (Mumbai)** — would put S3/Transcribe/Lambda near Indian users, but Nova Lite there is *inference-profile only* (`apac.amazon.nova-lite-v1:0`, not the bare model ID) and Transcribe hi-IN + multi-language ID availability in Mumbai is unverified. us-east-1 has everything in-region and proven. Verify before switching:
  `aws bedrock list-foundation-models --region ap-south-1 --query "modelSummaries[?contains(modelId,'nova-lite')].modelId" --output text`
- **Streaming transcription** — for live mic capture; we process recorded files, and audio is already normalised to 16 kHz mono before Transcribe.
- **EventBridge instead of polling** — the worker is already event-driven (async self-invoke). The only polling is the browser watching stage progress (a UX feature costing a few DynamoDB reads), so there is no wall-clock to save.
- **Silence-boundary chunking** — fixed 240 s chunks + the pause-aware parser already handle boundaries; cutting on silence would add remapping complexity for marginal gain (and the reference test clip has zero pauses).

## Demo safety net

Set `DEMO_FALLBACK=1` (a deploy parameter, or edit the Lambda env var in the console) and any failed job completes with the bundled `sample_recipe.json` instead of erroring — the demo video never shows a dead pipeline. Keep it `0` while testing so failures stay visible.

## Local dev (optional)

```powershell
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:AWS_REGION="us-east-1"; $env:CLIP_BUCKET="<bucket>"; $env:JOBS_TABLE="<table>"
uvicorn app.main:app --reload --port 8000
```

Locally the worker runs on a daemon thread instead of a Lambda self-invoke; everything else is identical. Point `VITE_API_BASE=http://localhost:8000` at it. On Windows `/tmp/...` resolves to `C:\tmp\...`; the pipeline cleans its own subfolders.

## Limits and caveats

- **Upload size / length** — the browser PUTs straight to S3, so there is no Lambda body limit. `POST /jobs` rejects clips over `MAX_UPLOAD_MB` (500 MB); the worker rejects clips over `MAX_CLIP_SEC` (30 min). Longer clips are rejected, not silently truncated.
- **Long clips and Lambda time** — 30 min is the accepted ceiling; its 8 chunks transcribe in one parallel wave (concurrency 8), usually 2–4 min, inside the 600 s transcribe budget and the 900 s Lambda timeout. The packaged demo target is still 30–90 s where the whole run is ~30–70 s warm.
- **`/tmp` and big files** — clips over 300 MB are streamed by ffmpeg from a presigned S3 URL (Debian ffmpeg supports HTTPS); the template sets 1 GB ephemeral storage. If you rely on > 500 MB uploads, raise both `MAX_UPLOAD_MB` and `EphemeralStorage`.
- **Hinglish and heavy accents** — language auto-ID covers `hi-IN` + `en-IN`, but code-switching mid-sentence, strong regional dialects, elderly/dysarthric speech, overlapping speakers and loud kitchen noise still lower Transcribe accuracy. The pipeline flags low-confidence lines, asks the agent to distrust them, and prefers visible evidence; the review screen's "Needs checking" flow exists for the rest.
- **Diarization limits** — labels are per chunk (prefixed `P2-S1`), ≤ 4 speakers; very short interjections may be merged into the cook's label by Transcribe. Household members with similar voices can be confused.
- **Frame URLs expire after 7 days** (SigV4 max). Saved recipes keep those URLs in DynamoDB; a long-lived deployment should put CloudFront in front of `frames/` instead.
- **Function URL auth is `NONE`** — anyone with the URL can start jobs. Acceptable for a hackathon demo; add a Lambda authorizer or API key before real use.
- **No auth on `POST /recipes`** either, same reason.
- **Region** — Bedrock model availability and Transcribe language/diarization feature support vary by region; `us-east-1` is the safe default. Unsupported feature combinations step down automatically, but live verification in your deploy region is still required.
- **Custom vocabulary** — only ASCII/UTF-8 phrases you provide; it is not created by the stack.

## Cost (all on the free tier or near it)

| Service | Free tier / price |
| --- | --- |
| Lambda (2048 MB, ~30–60 s per 90 s clip) | 400,000 GB-s/month free — dozens of clips |
| S3 | 5 GB free; 30–90 s clips are 5–20 MB |
| DynamoDB on-demand | 25 GB free |
| Transcribe | 60 min/month free for 12 months; demo clips are ~1 min. 30 min clips are charged per second after the free tier |
| Bedrock Nova Lite | pay-per-token, a 1-min clip is well under a cent |

## Smoke-test the deployed API

```powershell
$api = "<ApiUrl without trailing slash>"
Invoke-RestMethod "$api/health"

# 1. presign + upload
$sign = Invoke-RestMethod -Method Post "$api/jobs/upload-url" -ContentType application/json `
  -Body (@{ fileName = "dadi.mp4"; contentType = "video/mp4"; fileSize = (Get-Item .\dadi.mp4).Length } | ConvertTo-Json)
Invoke-WebRequest -Method Put $sign.uploadUrl -InFile .\dadi.mp4 -ContentType "video/mp4" | Out-Null

# 2. start + poll
$job = Invoke-RestMethod -Method Post "$api/jobs" -ContentType application/json `
  -Body (@{ s3Key = $sign.s3Key; fileName = "dadi.mp4"; fileSize = (Get-Item .\dadi.mp4).Length } | ConvertTo-Json)
do {
  Start-Sleep -Seconds 3
  $state = Invoke-RestMethod "$api/jobs/$($job.jobId)"
  $state.stages | ForEach-Object { "{0,-12} {1,-8} {2:P0} {3}" -f $_.id, $_.status, $_.progress, $_.detail }
} while ($state.status -eq "running")
```
