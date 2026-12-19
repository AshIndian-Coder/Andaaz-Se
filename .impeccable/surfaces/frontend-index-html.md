---
version: 1
slug: "frontend-index-html"
primary_target: "frontend/index.html"
related_targets: []
---

# Surface brief — frontend/index.html (the recipe view)

Scope: the single-screen recipe reader for the Andaaz Se web app, hosted as static files on S3. Visitor mode: Operate.

Audience: beginner home cooks following a family recipe video (dadi's cooking clip) — phone propped on the kitchen counter, or a laptop. Job: watch the video and follow the written recipe with hands and eyes busy; save the recipe for later.

Task: (1) watch the video beside the written steps; (2) tap a step to jump the video, and follow the active step as playback advances; (3) save the recipe. Proof/content: a real translated recipe (sample JSON authored as labeled demo data), drawn cue illustrations, mm:ss per step, dadi-word → measured-amount conversion chips. Constraints: no build step — plain static files for `aws s3 sync`; must work with no backend present (bundled sample recipe); API base configurable in `config.js`.

Chosen direction: candidate 3 of the grounded list — the **tailor's tape** world: the steel measuring tape and the body-measure vernacular every Indian household knows (हथमुठी, HISsa, unghliya → cups, tbsp, grams). The recipe is a tape: a graduated tick spine carries the steps, the cook's current position is a red mark that slides with the video, and every vague family instruction is reprinted at its exact measured position. Memorable moment: the red position mark gliding to the step the video is on — the tape measures the cook.

## Direction contract

THESIS: The recipe is a tape measure — every vague family instruction reprinted at its exact measured position, the cook's "now" a red mark sliding with the video. It refuses the category-default recipe card: hero photo, prose paragraphs, orange CTA, scattered card shadows.

OWN-WORLD: The tailor's steel tape. Ivory blade ground (#F4EFE3) with a lighter panel surface (#FAF7EE); warm ink-black print (#211D16) and warm grey-brown secondary (#5C5546); tape-red index marks (#C43D22, deep #9E2F1A) reserved for the current position and active step; steel hairline seams (#DDD5C2) divide panels; one deep bottle-green (#3F5D45) for the saved state only. Type: Khand (technical Devanagari–Latin sign voice) for display, Mukta (workhorse, Devanagari-capable) for body; tabular numerals on every measure. Cue frames: drawn ink line-art at one fixed scale.

STORY: A beginner opens dadi's recipe: video plays left, the tape-spined step column right. The current step burns red, its mm:ss matches the video, completed steps recede to ink ticks. Steps carry conversion chips («thoda sa» → about 2 tbsp). Save stamps the recipe as kept and it appears under Saved.

FIRST VIEWPORT: Slim header — wordmark "Andaaz Se · अंदाज़ से" left, Saved (count) and the Save recipe button right. Below, two work areas: the video player sticky left (~55%), the tape-ruler step column right (~45%). Above the steps, ingredients as one dense tabular list behind a hairline seam. The red position mark sits on the ruler at step 1; the first step already reads as current. Mobile: video sticky top, steps scroll beneath the same ruler.

FORM: Candidate 3 of the grounded list (tailor's tape / body-units world), assigned by roll seed:a804f89c739cdb4f. Raised with named disciplines: tabular figures for all measures (ikeda-datamatics); hairline seams divide panels, no stacked card shadows (dark-first-console); fixed-scale registered cue frames (botanical-folio); mm:ss on every step chip (labanotation); current burns brightest, the rest recede (transit-midnight); nothing labeled twice (saville-catalog).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Unresolved decisions

- Backend API shape: the save POST endpoint and recipe fetch route are the team's to define; `config.js` carries an empty `apiBase` until then.
- Final recipe content and the real cooking clip come from the team's pipeline; the bundled sample is labeled demonstration data.
- Captions file for the video is not authored yet.
