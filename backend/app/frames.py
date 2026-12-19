"""ffmpeg cue-frame extraction: one JPEG per cue time, uploaded to S3 and
returned as presigned URLs the browser can render directly.

Cue times come from three sources, all thinned together to MAX_FRAMES:
  * line starts (cue)          — the visual state while the words are spoken,
  * gesture offsets (gesture)  — just after a line with a vague quantity
                                  ("itna sa", "thodi si"), where the hand
                                  usually shows the amount,
  * even coverage (coverage)   — spread across the whole clip so long or quiet
                                  stretches still show the pan, flame, dish.
"""

from __future__ import annotations

import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from . import config, storage

ProgressFn = Callable[[float, str], None]

# Vague quantity words that usually come with a hand gesture showing "this
# much". Roman Hinglish + Devanagari.
_VAGUE_PATTERN = (
    r"thod[a-z]*|itn[a-z]*|mutthi|chutki|andaz[a-z]*|andaaz[a-z]*|bhar|katori|paav|"
    r"dedh|dhai|adha|aadha|zyad[a-z]*|kam|"
    r"pinch|handful|little|bit|some|dash|splash|"
    r"थोड़ा|थोडा|थोड़ी|थोड़े|इतना|इतनी|इतने|मुट्ठी|चुटकी|अंदाज़|अंदाज|भर|कटोरी|पाव|"
    r"डेढ़|ढाई|आधा|ज़्यादा|ज्यादा|कम"
)
# \b misbehaves on Devanagari: vowel signs are combining marks, not \w, so a
# "word boundary" lands mid-word. Use explicit script-aware lookarounds.
_WORD_CHAR = r"[\w\u0900-\u097F]"
_VAGUE_RE = re.compile(rf"(?i)(?<!{_WORD_CHAR})(?:{_VAGUE_PATTERN})(?!{_WORD_CHAR})")


def fmt_clock(total_sec: float) -> str:
    s = max(0, int(total_sec))
    return f"{s // 60}:{s % 60:02d}"


def clip_duration(path: str) -> float:
    try:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                path,
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        return max(0.0, float(out.stdout.strip()))
    except Exception:
        return 0.0


def has_vague_quantity(text: str) -> bool:
    return bool(_VAGUE_RE.search(text or ""))


def gesture_times(lines: list[dict], offset: float | None = None) -> list[float]:
    """Candidate frame times just after lines that contain a vague quantity.

    `lines` are transcript lines from transcribe.parse_transcript; `end` is
    optional, so fall back to a short spoken duration when it is missing.
    """
    delta = config.GESTURE_OFFSET_SEC if offset is None else offset
    out: list[float] = []
    for line in lines:
        if not isinstance(line, dict) or not has_vague_quantity(str(line.get("text") or "")):
            continue
        try:
            start = float(line.get("t", 0.0))
        except (TypeError, ValueError):
            start = 0.0
        try:
            end = float(line["end"]) if line.get("end") is not None else start + 1.2
        except (TypeError, ValueError):
            end = start + 1.2
        end = max(end, start + 0.4)
        out.append(round(end + delta, 2))
    return out


def pick_times(
    duration: float,
    cue_times: list[float],
    max_frames: int,
    extra_times: list[float] | None = None,
    coverage: int = 0,
) -> list[float]:
    """Unique, sorted, clamped frame times — thinned to `max_frames`.

    Backwards-compatible default (no extras, no coverage): a plain list of cue
    times, evenly thinned when there are more than `max_frames`; evenly spaced
    frames when there are no cue times at all.
    """
    ceiling = max(0.0, duration - 0.5) if duration > 0 else 0.0

    def clamp(value: float) -> float:
        return round(min(max(0.0, float(value)), ceiling), 2)

    cues = sorted({clamp(t) for t in cue_times})
    extras = sorted({clamp(t) for t in (extra_times or [])})
    # An extra within ~1 s of a cue adds nothing new.
    extras = [t for t in extras if all(abs(t - c) > 1.0 for c in cues)]

    cov: list[float] = []
    if duration > 0 and coverage > 0 and (cues or extras):
        n = max(1, min(int(coverage), max_frames))
        cov = [clamp(duration * (i + 0.5) / n) for i in range(n)]
        cov = [t for t in cov if all(abs(t - c) > 1.5 for c in cues + extras)]

    # Priority: gesture (3) > cue (2) > coverage (1). Same-time duplicates keep
    # the higher priority tag.
    by_time: dict[float, int] = {}
    for t in cov:
        by_time[t] = max(by_time.get(t, 0), 1)
    for t in cues:
        by_time[t] = max(by_time.get(t, 0), 2)
    for t in extras:
        by_time[t] = max(by_time.get(t, 0), 3)
    pool = sorted(by_time.items())  # [(t, priority), …]

    if not pool:
        if duration <= 0:
            return [0.0]
        n = min(5, max_frames)
        last = max(0.0, duration - 0.05)
        out: list[float] = []
        for i in range(n):
            t = round(min(duration * (i + 0.5) / n, last), 2)
            if t not in out:
                out.append(t)
        return out

    if len(pool) <= max_frames:
        return [t for t, _ in pool]

    # Over the cap: keep a few gesture frames (the insight words can't give),
    # then spread the remaining slots evenly across the timeline.
    chosen: set[float] = set()
    gesture_pool = [t for t, p in pool if p == 3]
    gesture_cap = max(1, max_frames // 3) if gesture_pool else 0
    if gesture_cap:
        if len(gesture_pool) <= gesture_cap:
            chosen.update(gesture_pool)
        else:
            for i in range(gesture_cap):
                idx = round(i * (len(gesture_pool) - 1) / (gesture_cap - 1)) if gesture_cap > 1 else 0
                chosen.add(gesture_pool[idx])

    remaining = max_frames - len(chosen)
    if remaining > 0:
        rest = [t for t, _ in pool if t not in chosen]
        if len(rest) <= remaining:
            chosen.update(rest)
        else:
            for i in range(remaining):
                idx = round(i * (len(rest) - 1) / (remaining - 1)) if remaining > 1 else len(rest) // 2
                chosen.add(rest[idx])
    return sorted(chosen)


def _run_ffmpeg(cmd: list[str], timeout: float = 90) -> bool:
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except Exception:
        return False
    return res.returncode == 0


def _extract_one(clip_path: str, t: float, out_path: str) -> bool:
    """Grab one JPEG at time `t`. Tries a width-capped scale first, then a
    plain 640 px scale, then no filter at all — odd codecs/dimensions fail the
    first form on some builds."""
    if os.path.exists(out_path):
        try:
            os.remove(out_path)
        except OSError:
            pass
    base = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{max(0.0, t):.2f}",
        "-i",
        clip_path,
        "-frames:v",
        "1",
    ]
    tail = ["-q:v", "4", out_path]
    filters = [
        f"scale='min({config.FRAME_WIDTH},iw)':-2",
        "scale=640:-2",
        None,
    ]
    for vf in filters:
        cmd = base + (["-vf", vf] if vf else []) + tail
        if _run_ffmpeg(cmd) and os.path.exists(out_path) and os.path.getsize(out_path) > 0:
            return True
    return False


def extract_cue_frames(
    job_id: str,
    clip_path: str,
    cue_times: list[float],
    on_progress: ProgressFn | None = None,
    extra_times: list[float] | None = None,
    duration: float | None = None,
) -> list[dict]:
    """Returns [{timeSec, url, label, _path}, …] in clip-time order.

    `clip_path` may be a local file or an https presigned S3 URL. `duration`
    can be passed when already probed (saves an ffprobe round-trip on remote
    clips). Frames that fail to extract are skipped; an empty list is a valid
    outcome (the pipeline then runs the agent on the transcript alone).
    """
    clip_sec = float(duration) if duration and duration > 0 else clip_duration(clip_path)
    times = pick_times(
        clip_sec,
        cue_times,
        config.MAX_FRAMES,
        extra_times=extra_times,
        coverage=config.COVERAGE_FRAMES,
    )
    work_dir = os.path.join("/tmp", f"frames-{job_id}")
    os.makedirs(work_dir, exist_ok=True)

    def grab(i: int, t: float) -> dict | None:
        out_path = os.path.join(work_dir, f"frame-{i:02d}.jpg")
        if not _extract_one(clip_path, t, out_path):
            return None
        key = storage.frame_key(job_id, i + 1)
        storage.upload_file(key, out_path, "image/jpeg")
        return {
            "timeSec": t,
            "url": storage.frame_url(key),
            "label": f"Frame at {fmt_clock(t)}",
            # Absolute path in /tmp — the agent reads the JPEG bytes
            # from here. Internal field: never included in the recipe.
            "_path": out_path,
        }

    # Grab frames in parallel (ffmpeg is single-threaded per process, so N
    # concurrent grabs use N cores); results are re-ordered into clip time.
    slots: list[dict | None] = [None] * len(times)
    workers = max(1, min(config.FRAME_CONCURRENCY, len(times)))
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(grab, i, t): i for i, t in enumerate(times)}
        for future in as_completed(futures):
            i = futures[future]
            try:
                slots[i] = future.result()
            except Exception:
                slots[i] = None
            done += 1
            if on_progress:
                on_progress(done / len(times), "Picking candidate frames…")

    return [frame for frame in slots if frame]
