"""The Strands Agent: turns a timestamped transcript + cue frames into the
concrete, measured Recipe the review screen renders.

Uses AWS Strands Agents (open source) with Amazon Bedrock (Nova Lite by
default). If the agent is unavailable or returns unparseable output, the
pipeline falls back to a deterministic transcript-derived recipe rather than
failing the job.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from typing import Any

from . import config

SYSTEM_PROMPT = """You are the recipe-writing agent inside "Andaaz Se". A home cook \
filmed a family recipe video (usually in Hindi, Hinglish or Indian English). The transcript \
is raw speech with timestamps; cue frames (JPEG images) from the same clip are attached \
after it, each labelled with its time.

Your job: rewrite the vague spoken instructions ("thoda sa", "mutthi bhar", "itni si", \
gestures) as concrete, measured recipe steps a beginner can follow without guessing, and \
keep the original vague words as the evidence.

What the transcript may contain — handle it honestly:
- Speech-to-text errors. Words may be misspelled, split, or wrong ("kadhai" → "kadai/kadhi", \
"chhonk" → "chonk", "bhuna" → "buna"). Read them in cooking context; never invent an \
ingredient that is not clearly supported by either a transcript line or a frame.
- Low-confidence lines. A line's "confidence" (0..1) is how sure the transcriber was; below \
0.6 it is a guess. Do not build a precise amount on a shaky line — keep the step, set \
needsCheck=true, and prefer what the frames show.
- Self-corrections and negations. Speakers often say an amount and then change it ("do \
chammach … nahi nahi, ek chammach"). Use the final corrected amount; mention the correction \
in measure if useful.
- Filler, repetition, false starts, background chatter. Ignore "haan ji", "dekho", "arre", \
coughs, TV/radio and other people talking in the background. Speaker labels help: S1, S2 … \
are different voices in the clip; in long clips "P2-S1" means part 2, speaker 1, and labels \
are per part so they may not match across parts. The cook is the speaker who gives the recipe \
instructions — do NOT turn a bystander's question or comment into a step.
- Slow or uneven speech. A sentence may be split across lines; read neighbouring lines \
together before deciding a step.
- Long gaps, non-recipe talk, or parts with no speech: skip them. Steps stay in clip-time order.
- Languages: Hindi, Hinglish (mixed Hindi + English) and English all occur. Keep dadiSaid in \
the original script/words as transcribed. Write step text in English.

Look at the cue frames. They show what the words cannot: how much is in the hand or spoon, \
the size of the pan, the flame, the colour, bubbles, texture. Use what you see to settle \
amounts — and when the frame contradicts a guess, trust the frame.
- The camera may not show the food, the hand may be out of frame, the shot may be dark or \
blurry, or it may show a face, a wall or an empty counter. If a frame does not clearly show \
the amount or action, say so in frameNote (e.g. "Camera does not show the bowl; amount from \
speech, flagged") and lower confidence / set needsCheck=true. Never describe something as \
visible when it is not.
- Some clips arrive with no frames at all (audio only). Then rely on the transcript and \
Indian cooking conventions, and flag every guessed amount with needsCheck=true.

Indian home-cooking measures — calibrate sensibly:
- "thoda sa" / "thoda" / "itna sa": spice powder or salt ≈ 1/4–1/2 tsp (a pinch); liquid like \
water or milk ≈ 1–2 tbsp; oil or ghee ≈ 1–2 tsp; chopped herbs ≈ 1 tsp.
- "chutki" ≈ a pinch (1/8 tsp). "mutthi bhar" (one fistful): chopped greens/herbs ≈ 1/2 cup \
packed; peanuts or gram flour ≈ 1/4 cup; whole spices ≈ 1 tbsp. "katori" ≈ 150 ml (a small \
Indian tea cup ≈ 100–150 ml). "paav" ≈ 1/4 kg. "dedh" = 1.5, "dhai" = 2.5, "adha" = 1/2.
- "bhar" means heaped: a heaped tsp ≈ 1.5 level tsp; "level" spoons are flat.
- When the clip says a count ("do aloo", "ek pyaz"), keep the count and can add a typical \
size/weight in the note or measure (e.g. 2 medium potatoes ≈ 400 g).

Return ONLY one JSON object, no markdown fences, no commentary, with this exact shape:
{
  "title": "short English title, e.g. Dadi Ki Adrak-Chai",
  "titleHi": "Devanagari title if the clip is Hindi, else omit",
  "tagline": "one sentence describing the dish",
  "servings": "display string, e.g. 1 cup or 2 servings",
  "ingredients": [{"amount": "1", "unit": "tsp", "name": "Ginger, crushed", "note": "optional"}],
  "steps": [
    {
      "timeSec": 10,
      "text": "concrete instruction in English with measured amounts and visual cues",
      "dadiSaid": "the original vague words, in the script they were spoken",
      "measure": "what the vague words were settled down to, e.g. 1 tbsp crushed",
      "confidence": 0.78,
      "needsCheck": true,
      "frameTime": 10,
      "frameNote": "short description of what the evidence frame shows"
    }
  ]
}

Rules:
- 5 to 12 steps, in clip-time order (for a long clip, at most 12 steps covering the key actions). Each timeSec must be one of the transcript timestamps or frame times you were given.
- Set `frameTime` to the exact timeSec of the cue frame that shows this step's action (pick from the cue-frame times you were given), and `frameNote` to a short description of what that frame shows. If no frame shows it, omit both.
- Use what you see in the frames plus normal cooking knowledge to translate vague amounts into plausible measures, and say in `measure` what you settled on.
- Set confidence to how sure you are the step matches the clip (0..1). Use needsCheck=true when an amount was guessed, a gesture was ambiguous, the transcript line was low-confidence, or the clip gives no visual evidence.
- Omit dadiSaid/measure on steps where the speech was already concrete.
- Keep `amount` and `unit` as strings. Never return numbers for them.
- Never invent a dish, ingredient or step that is not supported by the transcript or the frames. If the speech is too unclear to write a step, keep the step close to what was said, lower confidence, and set needsCheck=true.
"""

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _extract_json(text: str) -> dict:
    """Pull the first JSON object out of the model's reply."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        match = _JSON_RE.search(cleaned)
        if not match:
            raise ValueError("The agent did not return JSON.")
        value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("The agent returned JSON that is not an object.")
    return value


def _frame_blocks(frames: list[dict]) -> list[dict]:
    """Strands content blocks for every cue frame that has a local JPEG.
    `_path` is set by frames.extract_cue_frames and never leaves the worker."""
    blocks: list[dict] = []
    for i, frame in enumerate(frames):
        path = frame.get("_path")
        if not path or not os.path.exists(path):
            continue
        try:
            with open(path, "rb") as fh:
                data = fh.read()
        except OSError:
            continue
        blocks.append({"text": f"Cue frame {i + 1} — t={float(frame['timeSec']):.1f}s:"})
        blocks.append({"image": {"format": "jpeg", "source": {"bytes": data}}})
    return blocks


def _transcript_payload(transcript: list[dict]) -> list[dict]:
    """What the agent sees per line: contract fields plus the internal extras
    that help it (spoken end, speaker label, transcriber confidence)."""
    lines: list[dict] = []
    for line in transcript:
        item: dict[str, Any] = {"t": line.get("t"), "text": line.get("text")}
        for key in ("end", "speaker", "confidence"):
            if line.get(key) is not None:
                item[key] = line[key]
        lines.append(item)
    return lines


def _ask_agent(transcript: list[dict], frames: list[dict], clip_sec: float, file_name: str) -> dict:
    from strands import Agent
    from strands.models import BedrockModel

    try:
        model = BedrockModel(model_id=config.BEDROCK_MODEL_ID, region_name=config.REGION)
    except TypeError:
        model = BedrockModel(model_id=config.BEDROCK_MODEL_ID)

    agent = Agent(model=model, system_prompt=SYSTEM_PROMPT)

    lines = _transcript_payload(transcript)
    frame_times = [frame["timeSec"] for frame in frames]
    frames_note = (
        "The cue frames follow as images. Look at them before writing the recipe JSON."
        if frames
        else "No cue frames are available for this clip — work from the transcript alone and flag guessed amounts."
    )
    prompt = (
        f"Clip: {file_name} ({clip_sec:.1f} seconds)\n"
        f"Transcript lines (JSON):\n{json.dumps(lines, ensure_ascii=False)}\n"
        f"Cue-frame times (seconds): {json.dumps(frame_times)}\n"
        f"{frames_note}"
    )

    # Text first, then each frame (label + JPEG bytes): the model reads the
    # gesture and the pan, not just the words.
    result = agent([{"text": prompt}, *_frame_blocks(frames)])
    return _extract_json(str(result))


def _nearest_frame(frames: list[dict], t: float, slack: float = 12.0) -> dict | None:
    if not frames:
        return None
    best = min(frames, key=lambda f: abs(float(f["timeSec"]) - t))
    if abs(float(best["timeSec"]) - t) > slack:
        return None
    return {"url": best["url"], "label": best["label"], "timeSec": float(best["timeSec"])}


def _pick_cue(frames: list[dict], item: dict, time_sec: float) -> dict | None:
    """Prefer the frame the agent explicitly named via `frameTime`; fall back
    to the nearest frame in time. Only url/label/timeSec ever leave here."""
    frame_time = item.get("frameTime")
    if frame_time is not None:
        try:
            want = float(frame_time)
        except (TypeError, ValueError):
            want = None
        if want is not None:
            for frame in frames:
                if abs(float(frame["timeSec"]) - want) <= 0.6:
                    return {
                        "url": frame["url"],
                        "label": frame["label"],
                        "timeSec": float(frame["timeSec"]),
                    }
    return _nearest_frame(frames, time_sec)


def _clamp01(value: Any, default: float = 0.5) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return default


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return str(value)
    return str(value).strip()


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("true", "yes", "1")
    return default


def _normalise(
    raw: dict,
    job_id: str,
    file_name: str,
    frames: list[dict],
    clip_sec: float,
) -> dict:
    """Coerce the agent's JSON into the exact Recipe shape the frontend expects."""
    raw_steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    steps: list[dict] = []
    for i, item in enumerate(raw_steps):
        if not isinstance(item, dict):
            continue
        text = _text(item.get("text"))
        if not text:
            continue
        try:
            time_sec = max(0.0, float(item.get("timeSec", 0)))
        except (TypeError, ValueError):
            time_sec = 0.0
        confidence = _clamp01(item.get("confidence"), 0.6)
        needs_check = _as_bool(item.get("needsCheck"), confidence < 0.85)
        step: dict[str, Any] = {
            "id": f"s-{i + 1}",
            "index": i + 1,
            "timeSec": time_sec,
            "text": text,
            "confidence": confidence,
            "needsCheck": needs_check,
            "confirmed": False,
        }
        dadi_said = _text(item.get("dadiSaid"))
        measure = _text(item.get("measure"))
        if dadi_said:
            step["dadiSaid"] = dadi_said
        if measure:
            step["measure"] = measure
        cue = _pick_cue(frames, item, time_sec)
        if cue:
            frame_note = _text(item.get("frameNote"))
            if frame_note:
                cue["label"] = frame_note[:120]
            step["cueFrame"] = cue
        steps.append(step)

    steps.sort(key=lambda s: s["timeSec"])
    for i, step in enumerate(steps):
        step["index"] = i + 1

    ingredients: list[dict] = []
    for item in raw.get("ingredients") or []:
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"))
        if not name:
            continue
        ingredient: dict[str, Any] = {"amount": _text(item.get("amount"), "to taste"), "name": name}
        unit = _text(item.get("unit"))
        note = _text(item.get("note"))
        if unit:
            ingredient["unit"] = unit
        if note:
            ingredient["note"] = note
        ingredients.append(ingredient)

    recipe: dict[str, Any] = {
        "id": f"r-{job_id}",
        "title": _text(raw.get("title")) or _title_from_file(file_name),
        "servings": _text(raw.get("servings")) or "1 recipe",
        "ingredients": ingredients,
        "steps": steps,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    title_hi = _text(raw.get("titleHi"))
    tagline = _text(raw.get("tagline"))
    if title_hi:
        recipe["titleHi"] = title_hi
    if tagline:
        recipe["tagline"] = tagline
    if clip_sec > 0:
        recipe["clipSec"] = round(clip_sec, 2)
    return recipe


def _title_from_file(file_name: str) -> str:
    stem = file_name.rsplit(".", 1)[0]
    words = re.split(r"[-_\s]+", stem)
    pretty = " ".join(w.capitalize() for w in words if w)
    return pretty or "Family Recipe"


def build_recipe(
    job_id: str,
    file_name: str,
    transcript: list[dict],
    frames: list[dict],
    clip_sec: float,
) -> dict:
    raw = _ask_agent(transcript, frames, clip_sec, file_name)
    recipe = _normalise(raw, job_id, file_name, frames, clip_sec)
    if not recipe["steps"]:
        raise ValueError("The agent returned a recipe with no usable steps.")
    return recipe


def fallback_recipe(
    job_id: str,
    file_name: str,
    transcript: list[dict],
    frames: list[dict],
    clip_sec: float,
) -> dict:
    """Deterministic safety net when the model is unreachable: one step per
    transcript line, all flagged for human checking."""
    steps: list[dict] = []
    for i, line in enumerate(transcript):
        t = float(line.get("t", 0))
        step: dict[str, Any] = {
            "id": f"s-{i + 1}",
            "index": 0,
            "timeSec": t,
            "text": line.get("text", "").strip(),
            "confidence": 0.5,
            "needsCheck": True,
            "confirmed": False,
        }
        cue = _nearest_frame(frames, t)
        if cue:
            step["cueFrame"] = cue
        if step["text"]:
            steps.append(step)

    if not steps:
        steps.append(
            {
                "id": "s-1",
                "index": 0,
                "timeSec": 0.0,
                "text": "No speech was detected in this clip — watch the cue frame and write the step by hand.",
                "confidence": 0.2,
                "needsCheck": True,
                "confirmed": False,
                **({"cueFrame": _nearest_frame(frames, 0.0)} if _nearest_frame(frames, 0.0) else {}),
            }
        )

    steps.sort(key=lambda s: s["timeSec"])
    for i, step in enumerate(steps):
        step["index"] = i + 1

    recipe: dict[str, Any] = {
        "id": f"r-{job_id}",
        "title": _title_from_file(file_name),
        "servings": "1 recipe",
        "ingredients": [],
        "steps": steps,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    if clip_sec > 0:
        recipe["clipSec"] = round(clip_sec, 2)
    return recipe
