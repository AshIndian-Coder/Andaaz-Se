/**
 * Mock cue-frame generator for demo mode.
 *
 * The real backend returns S3/CloudFront image URLs in `CueFrame.url`. The
 * mock draws ink-on-ivory placeholder frames as data-URI SVGs so the review
 * screen has honest, labeled demonstration evidence without a clip.
 */

export type FrameMotif = 'kadhai' | 'ginger' | 'boil' | 'pour' | 'cup'

const INK = '#211d16'
const SOFT = '#5c5546'
const FAINT = '#8a8271'
const SEAM = '#ded6c3'
const MARK = '#c43d22'
const BLADE = '#f4efe3'

/** Motif artwork, drawn in the 320×180 frame's content area, as ink line-art. */
const MOTIFS: Record<FrameMotif, string> = {
  kadhai: `
    <path d="M96 78 H208"/>
    <path d="M96 78 Q160 138 208 78"/>
    <path d="M208 78 L260 62"/>
    <circle cx="265" cy="60" r="4"/>
    <path d="M110 90 Q160 102 194 90" stroke="${SOFT}" stroke-width="2"/>
    <path d="M138 60 q8 -12 0 -24 M168 56 q8 -12 0 -24" stroke="${SOFT}" stroke-width="2"/>
  `,
  ginger: `
    <ellipse cx="140" cy="88" rx="42" ry="17" transform="rotate(-12 140 88)"/>
    <ellipse cx="198" cy="74" rx="28" ry="12" transform="rotate(8 198 74)"/>
    <circle cx="228" cy="92" r="9"/>
    <path d="M120 82 l6 12 M138 78 l6 12 M156 76 l5 10" stroke="${SOFT}" stroke-width="2"/>
    <ellipse cx="122" cy="122" rx="17" ry="7" transform="rotate(-8 122 122)"/>
    <ellipse cx="122" cy="122" rx="7" ry="3" transform="rotate(-8 122 122)" stroke="${FAINT}" stroke-width="2"/>
  `,
  boil: `
    <path d="M86 96 H218"/>
    <path d="M86 96 Q160 152 218 96"/>
    <path d="M218 96 L266 82"/>
    <circle cx="271" cy="80" r="4"/>
    <path d="M100 108 Q160 120 204 108" stroke="${SOFT}" stroke-width="2"/>
    <circle cx="126" cy="74" r="6"/>
    <circle cx="158" cy="60" r="8"/>
    <circle cx="188" cy="72" r="5"/>
    <circle cx="150" cy="38" r="3.5"/>
    <path d="M178 40 q8 -10 0 -20" stroke="${SOFT}" stroke-width="2"/>
  `,
  pour: `
    <rect x="84" y="30" width="44" height="54" rx="9" transform="rotate(38 106 57)"/>
    <path d="M128 76 Q123 98 129 118"/>
    <path d="M136 79 Q131 98 136 114" stroke="${SOFT}" stroke-width="2"/>
    <path d="M100 128 H224"/>
    <path d="M100 128 Q162 166 224 128"/>
    <path d="M224 128 L270 115"/>
    <circle cx="275" cy="113" r="4"/>
    <path d="M118 120 l-7 -6 M142 117 l7 -6" stroke="${FAINT}" stroke-width="2"/>
  `,
  cup: `
    <path d="M124 84 H196"/>
    <path d="M128 84 L136 128 H184 L192 84"/>
    <path d="M192 94 q19 1 18 15 q-1 12 -19 12"/>
    <path d="M106 138 H214"/>
    <path d="M124 145 H196" stroke="${FAINT}" stroke-width="2"/>
    <path d="M150 66 q8 -12 0 -24 M172 62 q8 -12 0 -24" stroke="${SOFT}" stroke-width="2"/>
  `,
}

export function fmtClock(totalSec: number): string {
  const s = Math.max(0, Math.floor(totalSec))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/**
 * Build a mock cue frame as an SVG data URI: ivory blade, double hairline
 * border, the motif in ink, the clip time burned in at the lower left in tape
 * red, and a frame number at the top right.
 */
export function mockFrame(opts: { timeSec: number; motif: FrameMotif; frameNo: number }): string {
  const { timeSec, motif, frameNo } = opts
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180">` +
    `<rect width="320" height="180" fill="${BLADE}"/>` +
    `<rect x="7" y="7" width="306" height="166" fill="none" stroke="${INK}" stroke-width="2"/>` +
    `<rect x="14" y="14" width="292" height="152" fill="none" stroke="${SEAM}" stroke-width="1"/>` +
    `<g fill="none" stroke="${INK}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">${MOTIFS[motif]}</g>` +
    `<text x="22" y="160" font-family="Verdana, Geneva, sans-serif" font-size="13" font-weight="bold" fill="${MARK}">${fmtClock(timeSec)}</text>` +
    `<text x="298" y="28" text-anchor="end" font-family="Verdana, Geneva, sans-serif" font-size="10" fill="${FAINT}">F-${String(frameNo).padStart(2, '0')}</text>` +
    `</svg>`
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}