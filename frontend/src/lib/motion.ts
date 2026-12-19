import type { Transition, Variants } from 'motion/react'

/**
 * Shared motion tokens. One curve, two springs — extend these, don't fork
 * parallel ones per component. All animated properties are transform/opacity
 * (compositor-only); durations stay under 300ms for UI state changes, with
 * springs (bounce: 0, critically damped) reserved for anything interruptible.
 */

/** Strong ease-out for entering UI — matches the CSS tokens in index.css. */
export const EASE_OUT: [number, number, number, number] = [0.23, 1, 0.32, 1]

/** Critically damped settle — no overshoot on UI that simply arrives. */
export const SPRING_SETTLE: Transition = { type: 'spring', bounce: 0, duration: 0.4 }

/** Snappier critically damped spring for small state changes (chips, glyphs). */
export const SPRING_SNAPPY: Transition = { type: 'spring', bounce: 0, duration: 0.28 }

/**
 * Screen-to-screen: forward flows (upload → process → review) enter from the
 * right and exit left; going back reverses along the same path. Exit is
 * faster than enter so the new screen never waits on the old one.
 */
export const screenVariants: Variants = {
  enter: (direction: number) => ({ opacity: 0, x: direction * 24 }),
  center: { opacity: 1, x: 0, transition: SPRING_SETTLE },
  exit: (direction: number) => ({
    opacity: 0,
    x: direction * -16,
    transition: { duration: 0.16, ease: EASE_OUT },
  }),
}

/** Parent for one-shot staggered entrances (children use fadeItem/stepItem). */
export const staggerContainer: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.05, delayChildren: 0.04 } },
}

export const fadeItem: Variants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.28, ease: EASE_OUT } },
}

export const stepItem: Variants = {
  hidden: { opacity: 0, y: 12 },
  show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: EASE_OUT } },
}
