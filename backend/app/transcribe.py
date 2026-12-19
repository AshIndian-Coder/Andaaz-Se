"""Amazon Transcribe: language identification (hi-IN + en-IN), speaker
diarization, chunked parallel transcription for long clips, one retry per
chunk, and a speaker/confidence-aware transcript parser.

Audio arrives here already normalised to 16 kHz mono WAV by audio.py, so this
module never needs to know the original container or codec.

Every StartTranscriptionJob steps down optional features only when AWS rejects
the combination as unsupported (BadRequest / Validation), so a region or
language that cannot combine multi-language ID + diarization + vocabulary still
gets transcribed with the strongest settings it does support.
"""

from __future__ import annotations

import bisect
import json
import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from . import audio, config, storage

_client = boto3.client(
    "transcribe",
    region_name=config.REGION,
    config=Config(retries={"max_attempts": 4, "mode": "standard"}),
)

ProgressFn = Callable[[float, str], None]

# Multi-language identification is documented as best with >= 30 s of speech;
# shorter chunks use single-language identification instead.
MULTI_LANGUAGE_MIN_SEC = 30.0
# Start-transcription errors that mean "this combination of settings is not
# supported here" — try the next, simpler variant rather than failing the job.
_FALLBACK_START_CODES = {"BadRequestException", "ValidationException"}
_BREAK_PUNCTUATION = ".?!।॥"

# Degenerate-loop guard. On loud, music-backed or otherwise non-speech audio an
# ASR engine can repeat one character/word hundreds of times (observed on this
# project's real test clip with a local Whisper-tiny run: 333× "优" plus a
# music-intro hallucination). Transcribe is far more robust, but collapsing
# pathological runs and dropping loop lines is cheap and model-agnostic.
_MAX_CHAR_RUN = 6
_MAX_WORD_REPEAT = 3
_DEGENERATE_MIN_TOKENS = 12
_DEGENERATE_UNIQUE_RATIO = 0.25
_TOKEN_PUNCT = ".,!?;:\"'()[]{}।॥…-–—"


def _token_key(word: str) -> str:
    return word.strip(_TOKEN_PUNCT).casefold()


def _collapse_char_runs(text: str, limit: int = _MAX_CHAR_RUN) -> str:
    """Cap runs of one repeated character: 'abaaaaaaaac' -> 'abaaaaaac'."""
    if len(text) <= limit:
        return text
    out: list[str] = []
    run_char = ""
    run_len = 0
    for ch in text:
        if ch == run_char:
            run_len += 1
            if run_len > limit:
                continue
        else:
            run_char = ch
            run_len = 1
        out.append(ch)
    return "".join(out)


def _is_degenerate_line(text: str) -> bool:
    """True when a line looks like an ASR loop rather than speech."""
    tokens = [t for t in (_token_key(w) for w in text.split()) if t]
    if not tokens:
        return False
    for tok in tokens:
        if len(tok) >= 12 and max(tok.count(ch) for ch in set(tok)) / len(tok) > 0.6:
            return True
    if len(tokens) < _DEGENERATE_MIN_TOKENS:
        return False
    return len(set(tokens)) / len(tokens) <= _DEGENERATE_UNIQUE_RATIO


def _language_kwargs(chunk_duration: float) -> dict:
    if config.TRANSCRIBE_LANGUAGE != "auto":
        return {"LanguageCode": config.TRANSCRIBE_LANGUAGE}
    codes = list(config.TRANSCRIBE_LANGUAGES or ["hi-IN"])
    if len(codes) >= 2 and chunk_duration >= MULTI_LANGUAGE_MIN_SEC:
        return {"IdentifyMultipleLanguages": True, "LanguageOptions": codes}
    if len(codes) >= 2:
        return {"IdentifyLanguage": True, "LanguageOptions": codes}
    return {"LanguageCode": codes[0]}


def _settings(use_diarization: bool, use_vocab: bool) -> dict | None:
    settings: dict = {}
    if use_diarization and config.TRANSCRIBE_DIARIZATION and config.MAX_SPEAKERS >= 2:
        settings["ShowSpeakerLabels"] = True
        settings["MaxSpeakerLabels"] = config.MAX_SPEAKERS
    if use_vocab and config.VOCABULARY_NAME:
        settings["VocabularyName"] = config.VOCABULARY_NAME
    return settings or None


def _start_variants(base: dict, lang_kwargs: dict) -> list[dict]:
    """Ordered start_transcription_job parameter sets, richest first."""
    variants: list[dict] = []
    seen: set[str] = set()

    def add(params: dict) -> None:
        key = json.dumps(params, sort_keys=True, default=str)
        if key not in seen:
            seen.add(key)
            variants.append(params)

    def add_combo(lang: dict) -> None:
        both = _settings(True, True)
        vocab = _settings(False, True)
        diar = _settings(True, False)
        if both:
            add({**base, **lang, "Settings": both})
        if vocab:
            add({**base, **lang, "Settings": vocab})
        if diar:
            add({**base, **lang, "Settings": diar})
        add({**base, **lang})

    add_combo(lang_kwargs)
    if config.TRANSCRIBE_LANGUAGE == "auto":
        fixed = config.TRANSCRIBE_LANGUAGES[0] if config.TRANSCRIBE_LANGUAGES else "hi-IN"
        if lang_kwargs.get("LanguageCode") != fixed:
            add_combo({"LanguageCode": fixed})
    return variants


def _start_job(variants: list[dict]) -> None:
    """Start a transcription job, stepping down optional features only when AWS
    rejects the request as unsupported (BadRequest / Validation). Throttles and
    other errors are retried by boto3's standard retry mode and then raised."""
    last_exc: Exception | None = None
    for i, params in enumerate(variants):
        try:
            _client.start_transcription_job(**params)
            if i > 0:
                print(f"[transcribe] started with fallback settings variant {i}")
            return
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            msg = exc.response.get("Error", {}).get("Message", "")
            last_exc = exc
            if code in _FALLBACK_START_CODES and i < len(variants) - 1:
                print(f"[transcribe] variant {i} rejected ({code}: {msg[:140]}), trying simpler settings")
                continue
            raise
    if last_exc is not None:
        raise last_exc


def _run_chunk(
    job_id: str,
    chunk: dict,
    deadline_ts: float,
    chunk_key: str,
    on_progress: ProgressFn | None = None,
    cancel_event: threading.Event | None = None,
) -> dict:
    idx = int(chunk["index"])
    chunk_dur = float(chunk.get("duration") or 0.0)
    output_key = f"{config.TRANSCRIBE_PREFIX}{job_id}/chunk-{idx:03d}.json"
    last_error: Exception | None = None

    for attempt in range(2):
        # Unique per attempt: a Lambda async retry re-runs the whole pipeline
        # with the same jobId, so a fixed name would collide with the dead
        # attempt's job (ConflictException).
        name = f"andaaz-{job_id[:24]}-{idx:02d}-{uuid.uuid4().hex[:6]}" + (f"-r{attempt}" if attempt else "")
        base = {
            "TranscriptionJobName": name,
            "Media": {"MediaFileUri": f"s3://{config.BUCKET}/{chunk_key}"},
            "MediaFormat": "wav",
            "OutputBucketName": config.BUCKET,
            "OutputKey": output_key,
        }
        _start_job(_start_variants(base, _language_kwargs(chunk_dur)))
        started = time.time()

        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("Transcription cancelled after another chunk failed.")
            res = _client.get_transcription_job(TranscriptionJobName=name)
            job = res["TranscriptionJob"]
            status = job["TranscriptionJobStatus"]

            if status == "COMPLETED":
                # The output object can take a beat to appear after COMPLETED.
                raw = None
                for read_attempt in range(3):
                    try:
                        raw = storage.read_json(output_key)
                        break
                    except Exception:
                        if read_attempt == 2:
                            raise
                        time.sleep(1.5)
                data = json.loads(raw)
                return parse_result(data, offset=float(chunk.get("start", 0.0)), chunk_index=idx + 1)

            if status == "FAILED":
                reason = job.get("FailureReason", "unknown reason")
                last_error = RuntimeError(f"Transcribe failed: {reason}")
                break

            now = time.time()
            if now > deadline_ts:
                raise TimeoutError("Transcription took too long — try a shorter clip.")
            elapsed = now - started
            # Transcribe exposes no percentage; gentle time-based estimate.
            frac = min(0.9, 0.1 + elapsed / max(20.0, chunk_dur * 0.8))
            if on_progress:
                on_progress(frac, "Transcribing dadi's voice…")
            time.sleep(4)

        if attempt == 0:
            if time.time() + 10 > deadline_ts:
                break
            print(f"[transcribe] chunk {idx} failed ({last_error}); retrying once")
            time.sleep(1)

    raise last_error or RuntimeError("Transcribe failed.")


def run_transcribe(
    job_id: str,
    audio_path: str,
    duration: float,
    on_progress: ProgressFn | None = None,
) -> dict:
    """Transcribe a normalised WAV, splitting long audio into chunks.

    Returns:
        {
          "lines": [{t, text, end?, speaker?, confidence?, chunk?}, …],
          "languageCodes": [{language, seconds}, …],
          "speakers": int,   # max distinct speakers in any one chunk
          "chunks": int,
        }

    Raises RuntimeError / TimeoutError with a readable message on failure.
    Temporary S3 chunk WAVs are always cleaned up.
    """
    chunk_dir = os.path.join(os.path.dirname(audio_path) or ".", "chunks")
    os.makedirs(chunk_dir, exist_ok=True)
    chunks = audio.split_audio(audio_path, chunk_dir, config.CHUNK_SEC, duration)
    n = len(chunks)
    deadline_ts = time.time() + float(config.TRANSCRIBE_DEADLINE_SEC)

    weights = {int(c["index"]): max(1.0, float(c.get("duration") or 1.0)) for c in chunks}
    total_weight = sum(weights.values())
    progress = {int(c["index"]): 0.0 for c in chunks}
    lock = threading.Lock()

    def make_cb(idx: int) -> ProgressFn:
        def cb(frac: float, detail: str) -> None:
            with lock:
                progress[idx] = max(0.0, min(0.95, float(frac)))
                overall = sum(progress[k] * weights[k] for k in weights) / total_weight
                part = idx + 1
            if on_progress:
                if n > 1:
                    on_progress(min(0.95, overall), f"Transcribing audio part {part} of {n}…")
                else:
                    on_progress(min(0.95, overall), detail)

        return cb

    chunk_keys: list[str] = []
    results: dict[int, dict] = {}
    cancel_event = threading.Event()
    try:
        for chunk in chunks:
            idx = int(chunk["index"])
            key = f"{config.TRANSCRIBE_PREFIX}{job_id}/chunk-{idx:03d}.wav"
            storage.upload_file(key, chunk["path"], "audio/wav")
            chunk_keys.append(key)

        with ThreadPoolExecutor(max_workers=min(config.TRANSCRIBE_CHUNK_CONCURRENCY, n)) as pool:
            futures = {
                pool.submit(
                    _run_chunk,
                    job_id,
                    chunk,
                    deadline_ts,
                    chunk_keys[int(chunk["index"])],
                    make_cb(int(chunk["index"])),
                    cancel_event,
                ): int(chunk["index"])
                for chunk in chunks
            }
            first_error: Exception | None = None
            for future in as_completed(futures):
                idx = futures[future]
                try:
                    results[idx] = future.result()
                except Exception as exc:
                    if first_error is None:
                        first_error = exc
                        cancel_event.set()
                        for other in futures:
                            other.cancel()
            if first_error is not None:
                raise first_error
    finally:
        storage.delete_keys(chunk_keys)

    lines: list[dict] = []
    aggregated: dict[str, float] = {}
    max_speakers = 0
    for chunk in chunks:
        idx = int(chunk["index"])
        res = results[idx]
        max_speakers = max(max_speakers, int(res.get("speakers") or 0))
        for line in res["lines"]:
            if n > 1:
                line["chunk"] = idx + 1
                # Speaker labels are assigned per chunk by Transcribe; prefix
                # them so the agent can tell "part 1 speaker 1" from "part 2
                # speaker 1" (same label, possibly a different person).
                if line.get("speaker"):
                    line["speaker"] = f"P{idx + 1}-{line['speaker']}"
            else:
                line.pop("chunk", None)
            lines.append(line)
        for entry in res["languageCodes"]:
            aggregated[entry["language"]] = aggregated.get(entry["language"], 0.0) + entry["seconds"]
    lines.sort(key=lambda line: float(line["t"]))

    if on_progress:
        on_progress(1.0, "Timestamping utterances…")

    return {
        "lines": lines,
        "languageCodes": [
            {"language": code, "seconds": round(seconds, 2)}
            for code, seconds in sorted(aggregated.items(), key=lambda kv: -kv[1])
        ],
        "speakers": max_speakers,
        "chunks": n,
    }


def parse_result(data: dict, offset: float = 0.0, chunk_index: int = 1) -> dict:
    lines = parse_transcript(data, offset=offset, chunk_index=chunk_index)
    codes: list[dict] = []
    results = data.get("results") or {}
    raw_codes = results.get("language_codes") or []
    if not raw_codes and results.get("language_code"):
        # Single-language identification reports `language_code` (singular).
        raw_codes = [{"language_code": results.get("language_code"), "duration_in_seconds": 0}]
    for entry in raw_codes:
        if not isinstance(entry, dict):
            continue
        code = entry.get("language_code")
        if not code:
            continue
        try:
            seconds = float(entry.get("duration_in_seconds", 0) or 0)
        except (TypeError, ValueError):
            seconds = 0.0
        codes.append({"language": str(code), "seconds": round(seconds, 2)})
    return {
        "lines": lines,
        "languageCodes": codes,
        "speakers": len({line["speaker"] for line in lines if line.get("speaker")}),
        "chunk": chunk_index,
    }


def _speaker_lookup(data: dict) -> Callable[[float, str | None], str | None]:
    """Map a word's start time to its diarization speaker label.

    Transcribe's batch diarization output puts speaker labels on the items
    inside `results.speaker_labels.segments[].items[]` (start_time, end_time,
    speaker_label), aligned with `results.items[]` by timestamps; some outputs
    also put `speaker_label` directly on the result item. Both are supported.
    """
    by_start: list[tuple[float, str]] = []
    speaker_labels = (data.get("results") or {}).get("speaker_labels") or {}
    for seg in speaker_labels.get("segments") or []:
        if not isinstance(seg, dict):
            continue
        seg_label = seg.get("speaker_label")
        for it in seg.get("items") or []:
            if not isinstance(it, dict):
                continue
            label = it.get("speaker_label") or seg_label
            if not label:
                continue
            try:
                start = float(it["start_time"])
            except (KeyError, TypeError, ValueError):
                continue
            by_start.append((start, str(label)))
    by_start.sort(key=lambda pair: pair[0])
    starts = [pair[0] for pair in by_start]
    tolerance = 0.06

    def lookup(word_start: float, item_label: str | None) -> str | None:
        if item_label:
            return str(item_label)
        if not starts:
            return None
        i = bisect.bisect_left(starts, word_start - tolerance)
        best: int | None = None
        j = i
        while j < len(starts) and starts[j] <= word_start + tolerance:
            if best is None or abs(starts[j] - word_start) < abs(starts[best] - word_start):
                best = j
            j += 1
        return by_start[best][1] if best is not None else None

    return lookup


def parse_transcript(
    data: dict,
    offset: float = 0.0,
    chunk_index: int = 1,
    max_pause: float | None = None,
    max_chars: int | None = None,
) -> list[dict]:
    """Fold Transcribe's flat word/punctuation items into cue lines.

    A line breaks on:
      * sentence-ending punctuation (`. ? ! । ॥`),
      * a speaker change (when diarization labels are present),
      * a pause longer than `LINE_PAUSE_SEC` (default 3 s — generous for slow
        elderly speech; the agent also merges lines that were split),
      * growing past `MAX_LINE_CHARS` (default 160).

    Each line keeps internal extras for the agent: `end` (last word end),
    `speaker` (local label S1, S2…), `confidence` (mean word confidence), and
    `chunk` (1-based chunk number). The frontend's TranscriptLine model only
    reads `t` and `text`; extras never reach the API response.
    """
    pause_limit = config.LINE_PAUSE_SEC if max_pause is None else max_pause
    char_limit = config.MAX_LINE_CHARS if max_chars is None else max_chars

    items = (data.get("results") or {}).get("items") or []
    resolve_speaker = _speaker_lookup(data)
    lines: list[dict] = []
    words: list[str] = []
    start: float | None = None
    last_end: float | None = None
    speaker: str | None = None
    conf_sum = 0.0
    conf_n = 0
    collapsed = False
    speaker_map: dict[str, str] = {}

    def speaker_name(raw: str | None) -> str | None:
        if not raw:
            return None
        if raw not in speaker_map:
            speaker_map[raw] = f"S{len(speaker_map) + 1}"
        return speaker_map[raw]

    def flush() -> None:
        nonlocal words, start, last_end, speaker, conf_sum, conf_n, collapsed
        text = " ".join(words).strip()
        # Drop ASR-loop lines: near-constant vocabulary, or nothing but a
        # collapsed repeat. A dropped line simply produces no transcript text.
        unique = {_token_key(w) for w in words if _token_key(w)}
        loop_line = _is_degenerate_line(text) or (collapsed and len(unique) <= 1)
        if text and start is not None and not loop_line:
            line: dict = {
                "t": round(start + offset, 2),
                "text": text,
                "chunk": chunk_index,
            }
            if last_end is not None:
                line["end"] = round(last_end + offset, 2)
            if speaker is not None:
                line["speaker"] = speaker
            if conf_n > 0:
                line["confidence"] = round(conf_sum / conf_n, 2)
            lines.append(line)
        words = []
        start = None
        last_end = None
        speaker = None
        conf_sum = 0.0
        conf_n = 0
        collapsed = False

    for item in items:
        if not isinstance(item, dict):
            continue
        alternatives = item.get("alternatives") or []
        if not alternatives:
            continue
        alt0 = alternatives[0] or {}
        content = alt0.get("content")
        if content is None:
            continue

        kind = item.get("type")
        if kind == "punctuation":
            if words:
                words[-1] += _collapse_char_runs(str(content))
                if any(ch in content for ch in _BREAK_PUNCTUATION):
                    flush()
            continue
        if kind != "pronunciation":
            continue

        if "start_time" not in item or "end_time" not in item:
            continue
        try:
            word_start = float(item["start_time"])
            word_end = float(item["end_time"])
        except (TypeError, ValueError):
            continue

        cur_speaker = speaker_name(resolve_speaker(word_start, item.get("speaker_label")))
        if words:
            speaker_changed = speaker is not None and cur_speaker is not None and cur_speaker != speaker
            if speaker_changed:
                flush()
            elif (last_end is not None and word_start - last_end > pause_limit) or len(
                " ".join(words)
            ) > char_limit:
                flush()

        if start is None:
            start = word_start
            speaker = cur_speaker
        elif speaker is None and cur_speaker is not None:
            speaker = cur_speaker

        raw_content = str(content)
        content = _collapse_char_runs(raw_content)
        if content != raw_content:
            collapsed = True
        key = _token_key(content)
        if (
            key
            and len(words) >= _MAX_WORD_REPEAT
            and all(_token_key(w) == key for w in words[-_MAX_WORD_REPEAT:])
        ):
            # Degenerate repetition: keep the timing/confidence, drop the token.
            collapsed = True
            last_end = word_end
            try:
                conf_sum += float(alt0.get("confidence", 0.0) or 0.0)
                conf_n += 1
            except (TypeError, ValueError):
                pass
            continue

        words.append(content)
        last_end = word_end
        try:
            conf_sum += float(alt0.get("confidence", 0.0) or 0.0)
            conf_n += 1
        except (TypeError, ValueError):
            pass

    flush()
    return lines
