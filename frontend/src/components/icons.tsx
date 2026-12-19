/**
 * Drawn icon set — one stroke weight (1.9), round caps, currentColor.
 * No emoji, no glyph stand-ins.
 */

interface IconProps {
  className?: string
}

function base(className?: string) {
  return {
    viewBox: '0 0 24 24',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: 1.9,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    className,
    'aria-hidden': true,
  }
}

export function IconUpload({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M12 15V4" />
      <path d="M8 8l4-4 4 4" />
      <path d="M4 14v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4" />
    </svg>
  )
}

export function IconCheck({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M4.5 12.5 9.5 17.5 19.5 6.5" />
    </svg>
  )
}

export function IconX({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M6 6l12 12M18 6L6 18" />
    </svg>
  )
}

export function IconPencil({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M4 20l1-4L16 5l3 3L8 19l-4 1z" />
      <path d="M14 7l3 3" />
    </svg>
  )
}

/** Transcribe — a small waveform. */
export function IconWave({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 11v2" />
    </svg>
  )
}

/** Frames — corner brackets around a subject. */
export function IconFrame({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M4 9V6a2 2 0 0 1 2-2h3" />
      <path d="M15 4h3a2 2 0 0 1 2 2v3" />
      <path d="M20 15v3a2 2 0 0 1-2 2h-3" />
      <path d="M9 20H6a2 2 0 0 1-2-2v-3" />
      <rect x="10" y="10" width="4" height="4" />
    </svg>
  )
}

/** Strands agent — three nodes, wired together. */
export function IconAgent({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <circle cx="6" cy="16.5" r="2.2" />
      <circle cx="12" cy="5.5" r="2.2" />
      <circle cx="18" cy="16.5" r="2.2" />
      <path d="M7.3 14.7l3.4-7M13.3 7.7l3.4 7M8.2 16.5h7.6" />
    </svg>
  )
}

/** Recipe — a page with lines on it. */
export function IconRecipe({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M6 3h9l4 4v13a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1z" />
      <path d="M15 3v4h4" />
      <path d="M9 12.5h6M9 16.5h6" />
    </svg>
  )
}

/** Needs checking — an alert triangle. */
export function IconAlert({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <path d="M12 4.5 21 19.5H3z" />
      <path d="M12 10v4" />
      <path d="M12 17h.01" />
    </svg>
  )
}

/** The source clip — a film strip. */
export function IconFilm({ className }: IconProps) {
  return (
    <svg {...base(className)}>
      <rect x="3" y="5" width="18" height="14" rx="1.5" />
      <path d="M7 5v14M17 5v14" />
      <path d="M3 9.5h4M3 14.5h4M17 9.5h4M17 14.5h4" />
    </svg>
  )
}