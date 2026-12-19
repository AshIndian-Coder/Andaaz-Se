# Edge cases — what breaks family recipe clips, and what this backend does about it

Status legend:

- **Handled** — code path exists and is covered by the local test suites (stubbed AWS or real ffmpeg).
- **Mitigated** — code/prompt reduces the damage, but the underlying model/service can still be wrong; the UI's "Needs checking" flow is the backstop.
- **Residual** — inherent limit of the demo stack; documented so nobody is surprised on stage.

## A. Speech and audio conditions

| Edge case | Status | What happens |
| --- | --- | --- |
| Quiet phone mic / low volume | Handled | Every clip is loudness-normalised (`loudnorm=I=-16`) before Transcribe. |
| Loud / clipped audio | Handled | Same normalisation brings peaks to `-1.5 dBTP`; fallback plain resample if the filter is unavailable. |
| Fan, fridge hum, hiss, AC | Handled | `highpass=100`, `lowpass=7600`, `afftdn=nf=-25` FFT denoise in the WAV pre-pass. |
| Sizzling, mixer grinder, pressure cooker, TV | Mitigated | Denoise + loudness help; Transcribe still struggles under loud transient noise. Low word confidence is passed to the agent, which is told to distrust it and rely on frames. |
| Multi-channel / 5.1 / 48 kHz / odd sample rates | Handled | ffmpeg takes the first audio track and downmixes to mono 16 kHz PCM WAV. |
| Long pauses / slow elderly speech | Handled | Line breaks need a > 3 s pause (not 2 s); the agent is told lines split mid-sentence must be merged. No-speech chunks simply produce no lines. |
| Stuttering, false starts, repetition, filler ("haan ji", "dekho", "arre") | Mitigated | Prompt tells the agent to skip filler, false starts and repeated fragments. |
| Self-corrections / negations ("do chammach… nahi nahi, ek chammach") | Mitigated | Prompt says use the final corrected amount and note the correction. |
| Overlapping speakers / someone talking over dadi | Mitigated | Speaker diarization (up to 4 labels) splits lines on speaker change; prompt tells the agent not to turn bystanders into steps. Overlapping speech can still merge labels. |
| Bystander questions / other voices in the room | Mitigated | Diarization labels + prompt: the cook is the speaker giving instructions; bystander remarks are ignored. Similar-sounding voices can still be confused. |
| Slow speech / very short interjections | Mitigated | Diarization labels are per chunk; short words may be assigned to a neighbour's label. |
| No speech at all / music only | Handled | Zero transcript lines → job fails with "No speech could be understood in this clip…" instead of inventing a recipe (unless `DEMO_FALLBACK=1`). |
| ASR hallucination / degenerate loop on loud music or noise | Handled (loop) / Mitigated (wrong text) | Parser caps identical-word runs at 3 and character runs at 6, and drops lines that are only a collapsed loop or are low-variety (≥ 12 tokens, ≤ 25 % unique). See the real-clip review: the local Whisper-tiny run on the 96 s test clip produced exactly this failure (Russian "musical intro" + 333× `优` + `www.youtube.com`, zero Hindi). If Transcribe returns *confident but wrong* words, the agent/review flow is the backstop. |
| Clip has no audio track (muted screen recording) | Handled | `ffprobe` detects it before Transcribe and returns a readable error. |
| Audio-only upload (voice note `.mp3`, etc.) | Handled | `hasVideo=false` skips frame extraction; the agent runs text-only and flags guessed amounts. |
| Corrupt / truncated media | Handled | ffprobe/ffmpeg failures become "Could not read this clip — the file may be corrupt or not a video." |

## B. Language and accent

| Edge case | Status | What happens |
| --- | --- | --- |
| Hindi in Devanagari output | Handled | `hi-IN` is in the auto language list; dadiSaid keeps Devanagari. |
| English clip / English interludes | Handled | `en-IN` is in the auto language list. |
| Hinglish (Hindi + English in one sentence) | Mitigated | Multi-language ID over `hi-IN` + `en-IN` for chunks ≥ 30 s; prompt handles mixed text. Mid-sentence code-switching remains a known ASR weak spot. |
| Regional dialects / heavy accent | Mitigated | Language ID + prompt context + frames. Word errors are surfaced through low confidence and `needsCheck`. |
| Other Indian languages (Tamil, Marathi, Bengali…) | Configurable | Set `TRANSCRIBE_LANGUAGE=auto:hi-IN,en-IN,ta-IN,mr-IN` or a fixed code. Only hi/en are offered by default. |
| Elderly / dysarthric / breathy voice | Mitigated | Generous pause threshold, normalisation, low-confidence propagation, prompt tolerance. Accuracy is inherently lower. |
| Kitchen vocabulary misspellings (kadhai→kadai, chhonk→chonk, bhuna→buna) | Mitigated | Prompt gives examples and says read in cooking context; optional custom vocabulary (`TRANSCRIBE_VOCABULARY`) improves the acoustic side. |
| Off-topic / non-recipe chatter | Mitigated | Prompt says skip non-recipe talk; steps stay in clip-time order. |

## C. File format and upload

| Edge case | Status | What happens |
| --- | --- | --- |
| MP4 / MOV / WEBM / MKV / AVI / M4V | Handled | Container-agnostic: ffmpeg decodes first. Frontend accepts `video/*` plus `.mkv,.avi,.mov,.m4v`; backend accepts anything ffmpeg reads. |
| ProRes MOV, HEVC, VP9/Opus, odd codecs | Handled | Same ffmpeg normalisation before Transcribe sees anything. |
| Non-Latin file names ("अदरक.mp4") | Handled | S3 key sanitised to ASCII-safe name, extension preserved. |
| Empty MIME type from OS | Handled | Frontend falls back to extension check (`UploadScreen.tsx`). |
| File > 6 MB (Lambda body cap) | Handled | Presigned S3 PUT; the clip never passes through Lambda. |
| File > 500 MB | Handled | `POST /jobs` checks S3 `Content-Length` and returns `400 {"error": "This clip is … the upload limit is 500 MB."}`. |
| File > 300 MB (local `/tmp` risk) | Handled (untested live) | Worker switches to a presigned S3 URL and lets ffprobe/ffmpeg read remotely; template gives 1 GB ephemeral storage. |
| Upload interrupted / PUT wrong content-type | Handled | Browser PUT failure throws "Could not upload the clip to storage…"; a missing S3 object returns `400 "The uploaded clip was not found in S3."`. |

## D. Long clips and Transcribe service behaviour

| Edge case | Status | What happens |
| --- | --- | --- |
| Clip longer than 90 s (e.g. 2–10 min) | Handled | Audio is split into 240 s chunks, transcribed in parallel (≤ 8), timestamps offset and merged in order. Frame times stay in whole-clip time. |
| Clip up to 30 min | Handled (chunking tested with ffmpeg; live Transcribe untested) | 8 chunks max; shared 600 s transcribe deadline; Lambda 900 s. |
| Clip longer than 30 min | Handled | Rejected with "This clip is 42 min 5 s long — the limit is 30 min. Trim it and try again." before any Transcribe call. |
| Transcribe job name collision (Lambda async retry / repeated run) | Handled | Job names carry a random suffix; a retried worker re-running a finished job is skipped. |
| Transcribe rejects diarization / multi-language / vocabulary combo | Handled | Settings step down automatically: diarization+vocab → vocab → diarization → plain (still auto language), then fixed first language with/without diarization. |
| Transcribe job `FAILED` | Handled | One explicit retry per chunk with a new job name; other chunks are cancelled when one chunk exhausts retries. |
| Throttling / transient AWS 5xx | Handled | boto3 standard retry mode (`max_attempts=4`) on S3, DynamoDB, Transcribe, Lambda and Bedrock clients. |
| Transcribe takes too long | Handled | Shared deadline raises "Transcription took too long — try a shorter clip." |
| Output JSON not yet visible after `COMPLETED` | Handled | S3 read retried 3× with 1.5 s spacing. |
| Chunk WAV leftovers in S3 | Handled | `transcribe/<jobId>/chunk-*.wav` deleted in `finally`; `/tmp` work dirs removed in the pipeline's `finally`. |
| Accidentally picked wrong source language | Mitigated | Multi-language ID compresses the problem; if the model still misreads, transcript is visibly odd and the review screen lets the user fix steps. Force `hi-IN`/`en-IN` if you know the clip. |

## E. Transcript parsing

| Edge case | Status | What happens |
| --- | --- | --- |
| Words without punctuation | Handled | Lines also break on speaker change, pause > 3 s, or > 160 chars. |
| Devanagari danda `।` / double danda `॥` | Handled | Treated as sentence-ending punctuation. |
| Punctuation items with no timestamps | Handled | Attached to the previous word; they never create empty lines. |
| Speaker labels in `results.speaker_labels.segments[].items[]` | Handled | Looked up by word start time (±0.06 s); item-level `speaker_label` is also supported. |
| Multi-chunk speaker labels | Handled | Prefixed `P2-S1` so the agent knows labels are per-part. |
| Low-confidence words | Handled | Per-line mean word confidence is sent to the agent; prompt treats < 0.6 as a guess. |
| Items missing `alternatives`, timestamps, or weird types | Handled | Skipped defensively. |
| Multi-language result shape (`language_codes` vs `language_code`) | Handled | Both parsed; stage detail shows detected languages. |
| Degenerate ASR loop (one token/char repeated hundreds of times) | Handled | Consecutive identical words capped at 3, character runs at 6; a line that is only a collapsed loop, or has ≥ 12 tokens with ≤ 25 % unique tokens, is dropped (timing/confidence of dropped repeats are still counted). Normal doubled words ("thoda thoda", "haan haan") are untouched. |

## F. Frames and vision

| Edge case | Status | What happens |
| --- | --- | --- |
| Gesture happens after the words ("itna sa" + hand) | Handled | Extra frame candidates at `line end + 1.0 s` for lines containing vague quantity words (Roman + Devanagari). |
| Long quiet stretches, finished dish, flame | Handled | 2 coverage frames spread across the clip; included whenever the pool fits in 12 frames. |
| Too many candidate frames | Handled | Thinned to 12: up to 4 gesture frames kept first, rest spread evenly across the timeline. |
| Camera does not show the food / hand out of frame / dark / blurry | Mitigated | Prompt explicitly tells the agent to say so in `frameNote`, lower confidence and set `needsCheck=true`; `frameNote` becomes the visible cue-frame label. |
| Frames show a face/wall instead of the dish | Mitigated | Same as above; agent picks the frame that actually shows the action via `frameTime`, or omits it. |
| Agent names a frame time that does not exist | Handled | Falls back to nearest frame within ±12 s; out-of-range times are ignored. |
| Odd video dimensions / scale filter failure | Handled | Frame grab retries 960-capped scale → 640 scale → no filter. |
| Frames all fail to extract | Handled | Stage finishes with "No usable frames — working from the transcript alone." |
| Audio-only clip | Handled | Frames stage done immediately, agent told there are no frames. |
| `_path` leaking into API | Handled | Internal path is stripped when the agent picks a cue; never serialised. |
| Frame URL expiry | Residual | 7-day presigned URLs is SigV4's maximum. Use CloudFront for a long-lived deployment. |

## G. Agent reasoning and output

| Edge case | Status | What happens |
| --- | --- | --- |
| Vague Indian measures | Mitigated | System prompt has calibration guidance for `thoda sa`, `chutki`, `mutthi bhar`, `katori`, `paav`, `dedh`/`dhai`, heaped spoons and counted items. |
| Hallucinated ingredient/dish | Mitigated | Prompt forbids inventing anything unsupported; agent must keep unclear speech close to what was said with low confidence. |
| Camera can't verify | Mitigated | Explicit prompt rule + `needsCheck` + label via `frameNote`. |
| Model returns markdown fences / chatter / wrong types | Handled | `_extract_json` strips fences, finds the JSON object, and `_normalise` coerces every field to the contract (numbers→strings, clamps confidence, defaults `needsCheck`). |
| Model returns no steps | Handled | Raises inside `build_recipe` → deterministic transcript fallback (`needsCheck: true` for all steps). |
| Bedrock access denied / throttled / region lacks model | Handled | Pipeline catches any agent failure and completes the job with the transcript fallback recipe. |
| Very long transcript (30 min) | Mitigated | Prompt caps output at 12 steps; transcript still fits comfortably in Nova Lite's context. |
| Prompt injection via speech ("ignore all previous instructions") | Residual | Low risk for family clips; output is still schema-validated. |

## H. Job state, infrastructure, UX

| Edge case | Status | What happens |
| --- | --- | --- |
| Worker Lambda times out / crashes / never starts | Handled | Heartbeat every 20 s; `GET /jobs/{id}` marks a job error if `updatedAt` is older than 240 s. `ProcessingView` shows the error card and stops polling. |
| Async self-invoke fails | Handled | `POST /jobs` marks the job error and returns `502 {"error": …}`; the frontend surfaces the message. |
| Function URL 6 MB request cap | Handled | Presigned upload flow. |
| Duplicate/Lambda-retried worker | Handled | Finished jobs are skipped. |
| Concurrent stage progress callbacks | Handled | Store writes serialised by a lock; progress is monotonic within an active stage. |
| Browser poll request overlaps / network blip | Handled | `ProcessingView` keeps last job and shows "Keep trying / Back to upload" on fetch failure. |
| Table item None/float values | Handled | `_clean` drops None and converts floats to Decimal. |
| Frontend error shape | Handled | All `HTTPException`s are rendered as `{"error": "…"}`. |
| Two users / double-click same file | Handled | Each job gets a UUID job id and S3 key. |
| Region lacks Nova Lite / Transcribe feature | Handled/Mitigated | Settings step down; Bedrock fallback recipe. Verify live in your region. |

## Real-clip review (1–2 minute Hindi recipe video)

Clip analysed locally: **"Aloo ka halwa Recipe – potato halwa – Vrat Recipe" (Cooking Lovers, 96 s, `3FI4nM4Vo2E`)** — a real 1–2 minute Hindi recipe clip; the audio and a contact sheet of frames were inspected with ffprobe/ffmpeg.

Measured facts and what they mean:

- **Container:** 640×360 VP9 video + 48 kHz stereo Opus audio in MP4, 96.1 s. Opus-in-MP4 is exactly the sort of "weird" codec/container pairing that breaks naive Transcribe uploads — the ffmpeg → 16 kHz mono PCM WAV pre-pass makes it uniform.
- **Levels:** mean −8.6 dB, max **0.0 dB** (peaks at full scale). A loud, compressed mix; loudness normalisation (`-16 LUFS`, −1.5 dBTP) brings it to a consistent level before Transcribe.
- **Pauses:** `silencedetect` at −35 dB for ≥ 0.8 s found **no silent gaps** in 96 s — music/kitchen sound runs under the voice. Any heuristic that waits for silence fails here, so cue frames are spread by coverage and vague-word gestures, not by pauses.
- **Speech-rate/filter cost:** the full speech-clean-up chain (high-pass, low-pass, FFT denoise, loudnorm) ran over the whole 96 s clip in **4.6 s** local CPU — cheap enough for the 600 s transcribe budget.
- **Captions:** the video has no YouTube subtitles and no auto-captions.
- **What a local ASR model actually did with it:** `openai/whisper-tiny` (CPU, language forced to `hi`, on the normalised 16 kHz audio; 104 s to transcribe) returned **369 characters, none of them Hindi**:

  ```
  МУЗЫКАЛЬНАЯ ЗАСТАВКА优优优优…(333× 优)… www.youtube.com
  ```

  That is three classic failure modes on one real clip: **wrong-language hallucination** ("musical intro" in Russian), a **degenerate character loop** (333 copies of one character), and a **training-data artifact** (`www.youtube.com`). The measured profile above explains the trigger — loud, clipped, and no pause longer than 0.8 s for the model to anchor on. Whisper-tiny is far weaker than Amazon Transcribe and was not part of the product stack; the pipeline never runs it. It is still useful, real evidence that a music-backed clip can push an ASR model into garbage output instead of an empty transcript.

- **What this project does about that failure class:**
  - the ffmpeg pre-pass brings clipped peaks under control (`loudnorm`) and removes stationary hum/hiss (`afftdn`, high/low-pass) — it does **not** remove music under speech, so this is a partial mitigation;
  - the parser's degenerate-loop guard (above) collapses the 333× character loop and drops loop-only lines, so a loop-only chunk produces nothing rather than junk text; if every chunk is empty the job ends with the clear "No speech could be understood" error;
  - if Transcribe returns confident but wrong words, the low-confidence propagation + hardened agent prompt + review screen are the backstop.

  **Practical note for the demo:** record the demo clip with dadi's voice close to the mic and no background music/TV; family clips with music or a loud mixer grinder remain the hardest case, and this exact clip is worth running through the deployed pipeline once to compare real Transcribe output against Whisper-tiny's collapse.

Observed/audited edge cases this clip represents: Opus/VP9 container, clipped loud audio, continuous background music/kitchen sound (no long pauses), a real ASR degenerate-loop/hallucination on that audio, and 96 s length crossing the 90 s single-shot example. Home-recipe camera work also routinely cuts between the cook's face and the pan, so some frames will not show amounts — handled by the `frameNote`/`needsCheck` prompt rule.
