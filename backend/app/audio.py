"""ffprobe / ffmpeg helpers: inspect media, normalise audio to 16 kHz mono WAV
(with light speech cleanup), and split long audio into Transcribe-sized chunks.

Normalising before Transcribe means the original container/codec/sample-rate
never reaches Transcribe — MKV, AVI, ProRes MOV, 5.1 audio, odd WebM and
missing extensions all go through the same ffmpeg decoder first.
"""

from __future__ import annotations

import json
import math
import os
import subprocess

from . import config

# Single-pass speech cleanup: cut rumble/hiss, gentle FFT denoise (exhaust fan,
# fridge hum), loudness normalise so quiet phone mics and loud clips sit at the
# same level. Falls back to a plain resample if a filter is unavailable.
_SPEECH_FILTERS = "highpass=f=100,lowpass=f=7600,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11"


class MediaError(RuntimeError):
    """A problem with the uploaded media itself — safe to show to the user."""


def _run(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, errors="replace")
    except subprocess.TimeoutExpired as exc:
        raise MediaError("Timed out reading the clip — it may be corrupt, huge, or in an unsupported format.") from exc
    except FileNotFoundError as exc:
        raise MediaError("ffmpeg/ffprobe is not available in this runtime.") from exc
    except OSError as exc:
        raise MediaError(f"Could not run ffmpeg: {exc}") from exc


def probe(source: str, timeout: float = 120) -> dict:
    """Inspect a local path or remote URL. Raises MediaError if unreadable."""
    res = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            source,
        ],
        timeout=timeout,
    )
    if res.returncode != 0:
        raise MediaError("Could not read this clip — the file may be corrupt or not a video.")
    try:
        data = json.loads(res.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaError("Could not read this clip — the file may be corrupt.") from exc

    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
    video_streams = [
        s
        for s in streams
        if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")
    ]

    duration = 0.0
    for candidate in [fmt.get("duration")] + [s.get("duration") for s in streams]:
        try:
            value = float(candidate)
            if value > duration:
                duration = value
        except (TypeError, ValueError):
            continue

    audio = audio_streams[0] if audio_streams else {}
    video = video_streams[0] if video_streams else {}
    return {
        "duration": round(duration, 3),
        "hasAudio": bool(audio_streams),
        "hasVideo": bool(video_streams),
        "audioChannels": audio.get("channels"),
        "audioSampleRate": audio.get("sample_rate"),
        "audioCodec": audio.get("codec_name"),
        "videoCodec": video.get("codec_name"),
        "width": video.get("width"),
        "height": video.get("height"),
        "format": fmt.get("format_name"),
    }


def extract_normalized_audio(source: str, out_path: str, duration: float = 0.0) -> str:
    """Decode the first audio track to 16 kHz mono 16-bit PCM WAV.

    Tries with speech filters first; if the ffmpeg build lacks one of them or
    the filter graph fails, retries with a plain decode so a plain clip still
    transcribes. Raises MediaError if there is no usable audio."""
    timeout = max(120, min(600, int(duration * 1.2) + 60)) if duration else 300
    base = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        source,
        "-vn",
        "-sn",
        "-dn",
    ]
    tail = ["-ac", "1", "-ar", str(config.AUDIO_SAMPLE_RATE), "-c:a", "pcm_s16le", out_path]

    attempts = [
        base + ["-af", _SPEECH_FILTERS] + tail,
        base + tail,
    ]
    last_err = ""
    for cmd in attempts:
        if os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass
        res = _run(cmd, timeout=timeout)
        if res.returncode == 0 and os.path.exists(out_path) and os.path.getsize(out_path) > 1024:
            return out_path
        last_err = (res.stderr or "").strip().splitlines()[-1] if (res.stderr or "").strip() else "ffmpeg failed"
    raise MediaError(f"Could not extract audio from this clip — the audio track may be damaged ({last_err[:120]}).")


def split_audio(audio_path: str, out_dir: str, chunk_sec: int, duration: float) -> list[dict]:
    """Split a WAV into chunks of at most `chunk_sec` seconds.

    Returns [{index, start, duration, end, path}, …]. A clip shorter than one
    chunk is returned as-is (no extra copy). Every chunk starts on its own
    local timeline; callers add `start` back when merging timestamps."""
    total = duration if duration > 0 else probe(audio_path)["duration"]
    if total <= 0:
        raise MediaError("The audio track has no readable duration.")
    count = max(1, math.ceil(total / float(chunk_sec)))
    if count == 1:
        return [{"index": 0, "start": 0.0, "duration": round(total, 3), "end": round(total, 3), "path": audio_path}]

    chunks: list[dict] = []
    for i in range(count):
        start = float(i * chunk_sec)
        length = min(float(chunk_sec), total - start)
        if length <= 0:
            break
        out_path = os.path.join(out_dir, f"audio-{i:03d}.wav")
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{start:.3f}",
            "-t",
            f"{length:.3f}",
            "-i",
            audio_path,
            "-ac",
            "1",
            "-ar",
            str(config.AUDIO_SAMPLE_RATE),
            "-c:a",
            "pcm_s16le",
            out_path,
        ]
        res = _run(cmd, timeout=180)
        if res.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) <= 1024:
            raise MediaError("Could not split the audio for transcription.")
        actual = probe(out_path, timeout=30)["duration"] or length
        chunks.append(
            {
                "index": i,
                "start": round(start, 3),
                "duration": round(actual, 3),
                "end": round(start + actual, 3),
                "path": out_path,
            }
        )
    if not chunks:
        raise MediaError("Could not split the audio for transcription.")
    return chunks
