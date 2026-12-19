import { mockFrame } from './frames'
import type { Recipe, RecipeStep } from './types'

/**
 * The bundled demo recipe — demonstration data, not a real transcription.
 *
 * A 75-second clip of dadi making winter adrak-chai. Step times run on the
 * clip's clock. Three steps carry confidence below the 0.85 line, so the
 * review screen has honest "Needs checking" work to show. The team replaces
 * this with real pipeline output; the shape is the contract.
 */

const NEEDS_CHECK_BELOW = 0.85

type StepInput = Omit<RecipeStep, 'id' | 'index' | 'confirmed' | 'needsCheck'> & {
  id?: string
  needsCheck?: boolean
}

function step(partial: StepInput): RecipeStep {
  const needsCheck = partial.needsCheck ?? partial.confidence < NEEDS_CHECK_BELOW
  return {
    id: partial.id ?? `s-${partial.timeSec}`,
    index: 0, // filled in below
    confirmed: false,
    ...partial,
    needsCheck,
  }
}

const steps: RecipeStep[] = [
  step({
    timeSec: 0,
    text: 'Pour ½ cup (120 ml) of water into a small kadhai and set it over medium-high heat.',
    dadiSaid: 'थोड़ा पानी',
    measure: '½ cup · 120 ml',
    cueFrame: { url: mockFrame({ timeSec: 0, motif: 'kadhai', frameNo: 1 }), label: 'Water going into the kadhai', timeSec: 0 },
    confidence: 0.95,
  }),
  step({
    timeSec: 10,
    text: 'Crush a 2.5 cm piece of ginger with the back of a spoon until it frays — about 1 tbsp — and drop it into the water.',
    dadiSaid: 'अदरक थोड़ा सा',
    measure: '1 tbsp crushed · a 2.5 cm piece',
    cueFrame: { url: mockFrame({ timeSec: 10, motif: 'ginger', frameNo: 2 }), label: 'Ginger, crushed with a spoon', timeSec: 10 },
    confidence: 0.78,
  }),
  step({
    timeSec: 20,
    text: 'Let it boil hard. The first big bubble breaks the surface at 0:24 — that, not a timer, is the signal.',
    cueFrame: { url: mockFrame({ timeSec: 24, motif: 'boil', frameNo: 3 }), label: 'The first big bubble', timeSec: 24 },
    confidence: 0.91,
  }),
  step({
    timeSec: 30,
    text: "Stir in 1½ tsp of CTC tea leaves — once, so the leaves don't clump.",
    dadiSaid: 'पत्ती चुटकी के बराबर',
    measure: '1½ tsp, level',
    confidence: 0.83,
  }),
  step({
    timeSec: 38,
    text: 'Simmer for 40 seconds. The water should turn deep amber — the colour inside a marigold.',
    confidence: 0.96,
  }),
  step({
    timeSec: 48,
    text: 'Pour in 250 ml of full-cream milk in a steady stream, down the side of the kadhai.',
    cueFrame: { url: mockFrame({ timeSec: 48, motif: 'pour', frameNo: 4 }), label: 'Milk in, steady stream', timeSec: 48 },
    confidence: 0.89,
  }),
  step({
    timeSec: 56,
    text: 'Add 2 tsp sugar and a pinch of salt. Taste after the second boil, not before — sugar settles as the chai reduces.',
    dadiSaid: 'चीनी मुट्ठी भर',
    measure: '2 tsp · a pinch of salt',
    confidence: 0.72,
  }),
  step({
    timeSec: 62,
    text: "Let the chai rise three times. Lift the kadhai off the flame between each rise so it doesn't boil over.",
    confidence: 0.93,
  }),
  step({
    timeSec: 70,
    text: 'Strain into a warm cup. Hold the strainer close — the steam carries half the ginger.',
    cueFrame: { url: mockFrame({ timeSec: 70, motif: 'cup', frameNo: 5 }), label: 'Strained into the cup', timeSec: 70 },
    confidence: 0.97,
  }),
].map((s, i) => ({ ...s, index: i + 1 }))

export const SAMPLE_RECIPE: Recipe = {
  id: 'sample-adrak-chai',
  title: 'Dadi Ki Adrak-Chai',
  titleHi: 'दादी की अदरक-चाय',
  tagline:
    'Winter morning in one cup — ginger crushed fresh, milk boiled in three waves. Every vague word from the clip, reprinted at its measured position.',
  servings: '1 cup',
  clipSec: 75,
  ingredients: [
    { amount: '½', unit: 'cup', name: 'Water', note: '120 ml' },
    { amount: '1', unit: 'tbsp', name: 'Ginger, crushed', note: 'one 2.5 cm piece' },
    { amount: '1½', unit: 'tsp', name: 'CTC tea leaves' },
    { amount: '250', unit: 'ml', name: 'Full-cream milk' },
    { amount: '2', unit: 'tsp', name: 'Sugar', note: 'adjust after the second boil' },
    { amount: '1', unit: 'pinch', name: 'Salt' },
  ],
  steps,
}

export function cloneSample(): Recipe {
  return structuredClone(SAMPLE_RECIPE)
}