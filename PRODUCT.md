# Product

<!-- impeccable:product-schema 1 -->

> Written by a subagent from the explicit brief + SUBMISSION_REQUIREMENTS.md (user directive: "go and make the best one").
> Facts inferred rather than confirmed are labeled *(inferred)*. Nothing here was confirmed in an interview.

## Platform

web

## Stack

React + Vite + TypeScript + Tailwind CSS — **user decision, 19 Dec 2026** (supersedes the earlier static-HTML inference). Builds to a static `dist/` that any static host (including S3) can serve. Frontend only: no backend code, infrastructure, or deployment scripts in this repo work stream.

## Users

- Beginner home cooks following a family recipe video — e.g. dadi's cooking clip. They prop a phone or laptop in the kitchen, watch the video, and follow the written recipe hands-and-eyes-busy. *(Inferred from brief + demo shot list)*
- Hackathon judges and demo-video viewers who must instantly grasp what the app does. *(Inferred from SUBMISSION_REQUIREMENTS.md §6)*

## Product Purpose

"Andaaz Se" turns vague family cooking videos ("thoda sa…", pointing gestures) into concrete, timestamped written recipes via an AWS pipeline (upload → S3 → transcription → Strands Agent). This frontend is the payoff screen: the clean recipe in written form beside the running video, and the recipe being saved. Success = a beginner can cook from it without pausing to decode vague instructions.

## Positioning

A recipe UI born from translation: every step is concrete (measures, visual cues) and tied to the moment in the video where that step happens. A neighboring recipe app could copy the layout; it cannot copy the pipeline.

## Operating Context

- Video + recipe JSON are produced by the team's AWS backend; the frontend consumes them. *(Inferred)*
- Deploy target: S3 static hosting → the folder must be plain static files, syncable with `aws s3 sync`. *(Inferred from brief)*
- The demo video shows: video playing alongside the written recipe, then the recipe being saved (SUBMISSION_REQUIREMENTS.md §10, shots 4–5).
- Judging includes "Design and usability — clear to pick up and easy to get around" and "execution — one feature that runs beats five that almost do."

## Capabilities and Constraints

Three screens *(pinned by user, 19 Dec 2026)*:

1. **Upload** — video upload screen (file picker / drop) plus a "Load sample result" demo action.
2. **Processing** — pipeline view showing Transcribe → frames → Strands agent → recipe, with per-stage progress.
3. **Review** — the final recipe with per-step evidence: timestamp, cue frame, confidence, "Needs checking" badges, and edit/confirm per step; the recipe can be saved.

- **Demo mode is mandatory before the backend exists:** a typed mock API layer ships with the frontend, and a "Load sample result" path reaches a finished review screen with mock data so the demo video can be recorded. The real endpoints the backend must implement are documented (contract only — no backend code).
- Kitchen context: glanceable from arm's length, big tap targets, minimal chrome, works on a phone and a laptop. *(Inferred)*
- Do not modify SUBMISSION_REQUIREMENTS.md. No backend code, Python, AWS infrastructure, server scripts, or deployment files.

## Evidence on Hand

- `SUBMISSION_REQUIREMENTS.md` — event rules, judging criteria, suggested demo shot list (shot 5: "Final clean recipe with cue images; a beginner follows it").
- No backend code, real recipe data, or video exists in the repo yet. The team supplies these; sample content is authored as clearly-labeled demonstration material.

## Product Principles

1. Cooking first: the kitchen is bright, hands-busy, glance-and-go — scanability beats decoration.
2. Specificity is the product: every step reads as a concrete instruction; the UI never reintroduces vagueness.
3. One screen, one job: video + recipe + save. No feeds, no accounts, no galleries.
4. Works without the backend: a bundled sample recipe keeps the demo alive.

## Accessibility & Inclusion

- Readable at arm's length and at a glance; strong contrast; large touch targets; visible keyboard focus; `prefers-reduced-motion` respected. *(Inferred from "beginner follows it" + judging criterion "clear to pick up and easy to get around")*