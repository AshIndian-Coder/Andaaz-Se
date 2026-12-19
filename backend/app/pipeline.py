"""The four-stage pipeline: transcribe → frames → Strands agent → recipe.

Runs inside the worker Lambda (self-invoked async) or, locally, on a daemon
thread. Every stage transition is written to DynamoDB immediately so the
frontend's 600 ms poll sees it. A heartbeat thread keeps `updatedAt` fresh so
GET /jobs can tell a dead worker (timed out / never started) from a slow one.

Hardening summary:
  * The clip is probed with ffprobe and its first audio track is decoded to
    16 kHz mono WAV before Transcribe sees it (container/codec/5.1-proof).
  * Clips up to MAX_CLIP_SEC are split into CHUNK_SEC chunks by transcribe.py.
  * Clips larger than MAX_LOCAL_CLIP_MB are read straight from S3 via a
    presigned URL instead of filling /tmp.
  * Audio-only clips skip frames and run the agent on the transcript.
  * An empty transcript is an error ("no speech"), never a made-up recipe.
"""

from __future__ import annotations

import json
import os
import shutil
import threading
import time

from . import agent, audio, config, frames as frames_mod, storage, store, transcribe
from .schema import Recipe

STAGE_LABELS = {
    "transcribe": "Transcribe",
    "frames": "Extract cue frames",
    "strands": "Strands Agent",
    "recipe": "Assemble recipe",
}
STAGE_ORDER = ["transcribe", "frames", "strands", "recipe"]

NO_SPEECH_MESSAGE = (
    "No speech could be understood in this clip. Make sure dadi's voice is clear in the "
    "audio — or try another clip."
)
STALE_MESSAGE = (
    "The analysis stopped responding — the worker timed out or never started. Please try again."
)

# Serialises read-modify-write job updates inside the worker process (transcribe
# chunk progress callbacks run on pool threads).
_STORE_LOCK = threading.Lock()


def initial_stages() -> list[dict]:
    return [
        {"id": stage_id, "label": STAGE_LABELS[stage_id], "status": "pending", "progress": 0.0}
        for stage_id in STAGE_ORDER
    ]


def _set_stage(
    job_id: str,
    stage_id: str,
    status: str | None = None,
    progress: float | None = None,
    detail: str | None = None,
) -> None:
    with _STORE_LOCK:
        job = store.get_job(job_id)
        if job is None:
            return
        stages = job.get("stages") or initial_stages()
        for stage in stages:
            if stage.get("id") != stage_id:
                continue
            was_active = stage.get("status") == "active"
            if status is not None:
                stage["status"] = status
            if progress is not None:
                value = round(max(0.0, min(1.0, float(progress))), 3)
                # Progress within one active stage never moves backwards, even
                # if two chunk threads report slightly out of order.
                if status in (None, "active") and stage.get("status") == "active" and was_active:
                    value = max(value, float(stage.get("progress") or 0.0))
                stage["progress"] = value
            if detail is not None:
                stage["detail"] = detail
        store.update_job(job_id, stages=stages)


def _mark_active_error(job_id: str, message: str) -> None:
    with _STORE_LOCK:
        job = store.get_job(job_id)
        if job is None:
            return
        stages = job.get("stages") or initial_stages()
        for stage in stages:
            if stage.get("status") == "active":
                stage["status"] = "error"
                stage["detail"] = message[:160]
        store.update_job(job_id, status="error", error=message[:400], stages=stages)


def _complete_with_sample(job_id: str, reason: str) -> None:
    """DEMO_FALLBACK=1: finish with the bundled sample instead of failing."""
    with _STORE_LOCK:
        job = store.get_job(job_id)
        if job is None:
            return
        stages = job.get("stages") or initial_stages()
        for stage in stages:
            stage["status"] = "done"
            stage["progress"] = 1.0
        stages[-1]["detail"] = f"Demo fallback — {reason[:80]}"
        with open(os.path.join(os.path.dirname(__file__), "sample_recipe.json"), encoding="utf-8") as f:
            recipe = json.load(f)
        store.update_job(job_id, status="done", stages=stages, recipe=recipe, error=None)


def is_stale(job: dict | None, now: float | None = None) -> bool:
    """A running job whose heartbeat stopped for longer than STALE_JOB_SEC."""
    if not job or job.get("status") != "running":
        return False
    current = time.time() if now is None else now
    try:
        last = float(job.get("updatedAt") or job.get("createdAt") or 0)
    except (TypeError, ValueError):
        last = 0.0
    return (current - last) > float(config.STALE_JOB_SEC)


def reap_if_stale(job_id: str, job: dict | None = None) -> dict | None:
    """If the job looks dead, mark it errored and return the updated document.
    Re-reads first so a heartbeat that landed just now is never overridden."""
    job = job if job is not None else store.get_job(job_id)
    if not is_stale(job):
        return job
    fresh = store.get_job(job_id)
    if not is_stale(fresh):
        return fresh
    print(f"[pipeline] job {job_id} is stale — marking it errored")
    _mark_active_error(job_id, STALE_MESSAGE)
    return store.get_job(job_id)


def _fmt_len(sec: float) -> str:
    total = max(0, int(round(sec)))
    minutes, seconds = divmod(total, 60)
    if not minutes:
        return f"{seconds} s"
    return f"{minutes} min" if seconds == 0 else f"{minutes} min {seconds} s"


def _too_long_message(duration: float) -> str:
    return (
        f"This clip is {_fmt_len(duration)} long — the limit is "
        f"{_fmt_len(config.MAX_CLIP_SEC)}. Trim it and try again."
    )


def run(job_id: str) -> None:
    job = store.get_job(job_id)
    if job is None:
        print(f"[pipeline] unknown job {job_id}")
        return
    if job.get("status") != "running":
        # A Lambda async retry after the job already finished/errored.
        print(f"[pipeline] job {job_id} is already {job.get('status')} — skipping")
        return

    clip_key = job.get("clipKey") or ""
    file_name = job.get("fileName") or "clip.mp4"
    work_dir = os.path.join("/tmp", f"job-{job_id}")
    os.makedirs(work_dir, exist_ok=True)
    frames_dir = os.path.join("/tmp", f"frames-{job_id}")

    stop_beat = threading.Event()

    def _beat() -> None:
        while not stop_beat.wait(config.HEARTBEAT_SEC):
            store.touch_job(job_id)

    beat = threading.Thread(target=_beat, name=f"heartbeat-{job_id[:8]}", daemon=True)
    beat.start()

    try:
        # 0 ── Probe + normalise the audio --------------------------------
        _set_stage(job_id, "transcribe", "active", 0.03, "Clip received — checking the audio track…")
        head = storage.head_object(clip_key) or {}
        try:
            size_bytes = int(head.get("ContentLength") or job.get("fileSize") or 0)
        except (TypeError, ValueError):
            size_bytes = 0
        local_limit = config.MAX_LOCAL_CLIP_MB * 1024 * 1024
        if size_bytes and size_bytes > local_limit:
            # Too big for /tmp: let ffprobe/ffmpeg read it straight from S3.
            source: str = storage.clip_presign_get(clip_key, expires=config.TRANSCRIBE_DEADLINE_SEC + 900)
        else:
            local_clip = os.path.join(work_dir, "clip")
            storage.download_clip(clip_key, local_clip)
            source = local_clip

        info = audio.probe(source)
        duration = float(info.get("duration") or 0.0)
        if duration > config.MAX_CLIP_SEC:
            raise RuntimeError(_too_long_message(duration))
        if not info.get("hasAudio"):
            raise RuntimeError("This clip has no audio track — we need dadi's voice to write the recipe.")

        audio_path = os.path.join(work_dir, "audio.wav")
        _set_stage(job_id, "transcribe", "active", 0.06, "Cleaning up the audio for transcription…")
        audio.extract_normalized_audio(source, audio_path, duration)
        if duration <= 0:
            duration = float(audio.probe(audio_path).get("duration") or 0.0)
            if duration > config.MAX_CLIP_SEC:
                raise RuntimeError(_too_long_message(duration))
        if duration <= 0:
            raise RuntimeError("This clip has no readable audio length — it may be empty or corrupt.")

        # 1 ── Transcribe -------------------------------------------------
        _set_stage(job_id, "transcribe", "active", 0.08, "Transcribing dadi's voice…")
        tr = transcribe.run_transcribe(
            job_id,
            audio_path,
            duration,
            lambda p, d: _set_stage(job_id, "transcribe", "active", p, d),
        )
        lines = list(tr.get("lines") or [])
        if not lines:
            raise RuntimeError(NO_SPEECH_MESSAGE)

        # Only the contract fields go to DynamoDB / the browser; speaker,
        # confidence, end and chunk stay in-process for the agent.
        store.update_job(job_id, transcript=[{"t": float(line["t"]), "text": line["text"]} for line in lines])
        detail_bits = [f"{len(lines)} lines"]
        if int(tr.get("speakers") or 0) > 1:
            detail_bits.append(f"{tr['speakers']} speakers")
        if int(tr.get("chunks") or 1) > 1:
            detail_bits.append(f"{tr['chunks']} audio parts")
        languages = tr.get("languageCodes") or []
        codes = [str(entry.get("language")) for entry in languages if entry.get("language")]
        if codes:
            detail_bits.append(" + ".join(codes[:2]))
        _set_stage(job_id, "transcribe", "done", 1.0, " · ".join(detail_bits))

        # The WAV and its chunks are no longer needed; free /tmp for frames.
        shutil.rmtree(os.path.join(work_dir, "chunks"), ignore_errors=True)
        try:
            os.remove(audio_path)
        except OSError:
            pass

        # 2 ── Frames -----------------------------------------------------
        _set_stage(job_id, "frames", "active", 0.05, "Looking for the frame behind each line…")
        cue_frames: list[dict] = []
        if info.get("hasVideo"):
            gesture = frames_mod.gesture_times(lines)
            cue_frames = frames_mod.extract_cue_frames(
                job_id,
                source,
                [float(line["t"]) for line in lines],
                lambda p, d: _set_stage(job_id, "frames", "active", p, d),
                extra_times=gesture,
                duration=duration,
            )
        if cue_frames:
            _set_stage(job_id, "frames", "done", 1.0, "Matching gestures to frames…")
        else:
            _set_stage(job_id, "frames", "done", 1.0, "No usable frames — working from the transcript alone.")

        # 3 ── Strands agent ----------------------------------------------
        clip_sec = duration
        _set_stage(job_id, "strands", "active", 0.15, "Reading the transcript against the frames…")
        try:
            recipe = agent.build_recipe(job_id, file_name, lines, cue_frames, clip_sec)
            strands_detail = 'Measuring "thoda sa" against the gesture…'
        except Exception as exc:  # model access, throttling, unparseable output
            print(f"[pipeline] agent failed, using transcript fallback: {exc}")
            recipe = agent.fallback_recipe(job_id, file_name, lines, cue_frames, clip_sec)
            strands_detail = "Agent unavailable — steps derived from the transcript."
        _set_stage(job_id, "strands", "done", 1.0, strands_detail)

        # 4 ── Recipe -----------------------------------------------------
        _set_stage(job_id, "recipe", "active", 0.4, "Ordering the steps…")
        validated = Recipe(**recipe).model_dump(exclude_none=True)
        _set_stage(job_id, "recipe", "done", 1.0, "Attaching cue frames and evidence…")
        store.update_job(job_id, status="done", recipe=validated, error=None)

    except Exception as exc:
        print(f"[pipeline] job {job_id} failed: {exc}")
        if config.DEMO_FALLBACK:
            _complete_with_sample(job_id, str(exc))
        else:
            _mark_active_error(job_id, str(exc))
    finally:
        stop_beat.set()
        beat.join(timeout=2)
        shutil.rmtree(work_dir, ignore_errors=True)
        # Local cue-frame JPEGs kept for the agent's vision input.
        shutil.rmtree(frames_dir, ignore_errors=True)
