"""Environment-driven configuration. One place, so the pipeline never reads
os.environ directly. Every value is defensive: a bad env var falls back to a
sane default instead of crashing the Lambda at cold start."""

import os


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


REGION: str = os.environ.get("AWS_REGION", "us-east-1")

# S3 bucket that holds clips/, frames/ and transcribe/ prefixes.
BUCKET: str = os.environ.get("CLIP_BUCKET", "")

# DynamoDB single table: pk = job#<id> | recipe#<id>.
TABLE: str = os.environ.get("JOBS_TABLE", "")

# Bedrock model for the Strands agent. Nova Lite needs no use-case form and is
# cheap; swap for a Claude model if your account has access.
BEDROCK_MODEL_ID: str = os.environ.get("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")

# Transcribe language mode:
#   "auto"  → detect language(s). Multi-language identification (hi-IN + en-IN)
#             for chunks >= 30 s, single-language identification below that.
#   "hi-IN" / "en-IN" / … → force one language (skips detection).
# Also accepts "auto:hi-IN,en-IN" to override the offered language list.
_raw_lang = (os.environ.get("TRANSCRIBE_LANGUAGE", "auto") or "auto").strip()
if _raw_lang.lower().startswith("auto:"):
    TRANSCRIBE_LANGUAGE = "auto"
    TRANSCRIBE_LANGUAGES = [
        code.strip() for code in _raw_lang.split(":", 1)[1].split(",") if code.strip()
    ] or ["hi-IN", "en-IN"]
else:
    TRANSCRIBE_LANGUAGE = _raw_lang or "auto"
    TRANSCRIBE_LANGUAGES = ["hi-IN", "en-IN"]

# Speaker diarization: separates the cook from family / bystanders / TV. If the
# language/model combination rejects it, transcribe.py retries without it.
TRANSCRIBE_DIARIZATION: bool = os.environ.get("TRANSCRIBE_DIARIZATION", "1") != "0"
MAX_SPEAKERS: int = max(2, min(10, _int("MAX_SPEAKERS", 4)))

# Optional Transcribe custom vocabulary (created once via the AWS CLI). When
# set, StartTranscriptionJob uses it for kitchen words (kadhai, tadka, chhonk,
# bhuna, jeera, hing, atta, ghee, chammach, mutthi, katori…). If AWS rejects
# the vocabulary name, transcribe.py steps down to a run without it.
VOCABULARY_NAME: str = (os.environ.get("TRANSCRIBE_VOCABULARY", "") or "").strip()

# Every clip's audio is decoded to 16 kHz mono PCM WAV before Transcribe sees it.
AUDIO_SAMPLE_RATE: int = 16000

# Audio normalisation + chunking. Audio is converted to 16 kHz mono PCM WAV
# before Transcribe sees it, which makes container/codec/format issues moot.
CHUNK_SEC: int = max(60, _int("CHUNK_SEC", 240))
MAX_CLIP_SEC: int = max(CHUNK_SEC, _int("MAX_CLIP_SEC", 1800))  # 30 minutes
MAX_UPLOAD_MB: int = max(1, _int("MAX_UPLOAD_MB", 500))
# Clips up to this size are downloaded to /tmp; larger ones are read straight
# from S3 with a presigned URL so the 512 MB–1 GB /tmp disk cannot fill up.
MAX_LOCAL_CLIP_MB: int = max(1, _int("MAX_LOCAL_CLIP_MB", 300))
# Wall-clock budget for the whole transcribe stage (all chunks). Keeps the
# worker inside the 900 s Lambda ceiling so frames + agent still have room.
TRANSCRIBE_DEADLINE_SEC: int = max(60, _int("TRANSCRIBE_DEADLINE_SEC", 600))
TRANSCRIBE_CHUNK_CONCURRENCY: int = max(1, _int("TRANSCRIBE_CHUNK_CONCURRENCY", 8))
# Parallel ffmpeg frame grabs (Lambda has 2 vCPUs; each ffmpeg is single-threaded).
FRAME_CONCURRENCY: int = max(2, min(12, _int("FRAME_CONCURRENCY", 6)))
# Route browser clip uploads through the S3 Transfer Acceleration endpoint
# (bucket must have AccelerationConfiguration enabled). Off by default: the
# regional endpoint is free and fine for short clips.
S3_TRANSFER_ACCELERATION: bool = os.environ.get("S3_TRANSFER_ACCELERATION", "0").strip() in ("1", "true", "True")
# Word-level items below this confidence are counted as "low confidence".
LOW_WORD_CONFIDENCE: float = _float("LOW_WORD_CONFIDENCE", 0.6)

# Transcript line shaping. Slow speakers (dadi) pause mid-sentence, so the
# pause threshold is deliberately generous; the agent also merges split lines.
LINE_PAUSE_SEC: float = _float("LINE_PAUSE_SEC", 3.0)
MAX_LINE_CHARS: int = max(40, _int("MAX_LINE_CHARS", 160))

# Cue frames.
MAX_FRAMES: int = max(1, _int("MAX_FRAMES", 12))
FRAME_WIDTH: int = max(320, _int("FRAME_WIDTH", 960))
# Extra frames taken just after a line that contains a vague phrase — the
# gesture ("itna sa") usually lands at or a moment after the words.
GESTURE_OFFSET_SEC: float = _float("GESTURE_OFFSET_SEC", 1.0)
# Frames spread across the whole clip so long / quiet stretches still show the
# pan, the flame, the finished dish.
COVERAGE_FRAMES: int = max(0, _int("COVERAGE_FRAMES", 2))

# Job liveness. The worker heartbeats updatedAt every HEARTBEAT_SEC; GET /jobs
# marks a job error if nothing has touched it for STALE_JOB_SEC (e.g. the
# async worker never started or was killed by the Lambda limit).
HEARTBEAT_SEC: int = max(5, _int("HEARTBEAT_SEC", 20))
STALE_JOB_SEC: int = max(HEARTBEAT_SEC * 3, _int("STALE_JOB_SEC", 240))

# 1 = if any pipeline stage fails, finish the job with the bundled sample
# recipe instead of erroring. Set to 1 before recording the demo, 0 while
# testing so failures stay visible.
DEMO_FALLBACK: bool = os.environ.get("DEMO_FALLBACK", "0") == "1"

# Presigned upload URL lifetime, and frame URL lifetime (7 days is SigV4's max).
UPLOAD_URL_TTL: int = 900
FRAME_URL_TTL: int = 604800

CLIP_PREFIX = "clips/"
FRAME_PREFIX = "frames/"
TRANSCRIBE_PREFIX = "transcribe/"
