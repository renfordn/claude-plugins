import type { FeatureView, SliceView } from '../../types'

export type ColorMode = 'auto' | 'day' | 'night'

// Palette 7 "Dusk": teal-grey (done), coral (now), mauve (next).
const DAY = '--ink:#2d2b33;--mut:#7a7885;--trk:#e3dfd6;--dF:#c9e6e3;--dI:#1f4f4b;--dA:#6fbfb8;--nF:#fbc6b8;--nI:#6a2f1f;--nA:#ef8f77;--nH:#fde0d6;--xF:#dfcbe6;--xI:#50346a;--xA:#b690c8'
const NIGHT = '--ink:#ece9f5;--mut:#9a97ab;--trk:#2c2b38;--dF:#243f3e;--dI:#cdeeeb;--dA:#7dcdc6;--nF:#4a2f2b;--nI:#fcd9cf;--nA:#f4a08a;--nH:#6a3d34;--xF:#382f4a;--xI:#e6d6ee;--xA:#b99ccc'

// Logical widths: sizeFor() gives the drawn pixels, so these set the aspect.
const W = 320
const W_WIDE = 656
const SIDE = 160
const GAP = 8
const FONT = 'system-ui,-apple-system,sans-serif'

const esc = (s: string): string =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

/** Cut to n characters (never inside a surrogate pair), ending in an ellipsis. */
export function clip(s: string, n: number): string {
  const chars = Array.from(s)
  return chars.length > n ? `${chars.slice(0, Math.max(1, n - 1)).join('').replace(/[ ,.;:]+$/, '')}…` : s
}

const MAX_WAVES = 12
const MAX_ROWS = 8
const SVG_LIMIT = 120_000

/** At most MAX_WAVES waves, a window that keeps the current one in view. */
function windowOf(waves: number[], cur: number): number[] {
  if (waves.length <= MAX_WAVES) return waves
  const at = cur < 0 ? waves.length - 1 : Math.max(0, waves.indexOf(cur))
  const start = Math.min(Math.max(0, at - Math.floor(MAX_WAVES / 2)), waves.length - MAX_WAVES)
  return waves.slice(start, start + MAX_WAVES)
}

/** At most MAX_ROWS slices of a wave, starting near the first one not yet done. */
function rowsOf(cells: SliceView[]): SliceView[] {
  if (cells.length <= MAX_ROWS) return cells
  const open = Math.max(0, cells.findIndex(c => c.status !== 'done'))
  const start = Math.min(Math.max(0, open - 2), cells.length - MAX_ROWS)
  return cells.slice(start, start + MAX_ROWS)
}

/** Greedy word wrap by an average glyph width, ellipsising past maxLines. */
export function wrap(text: string, width: number, size: number, maxLines: number): string[] {
  const perLine = Math.max(4, Math.floor(width / (size * 0.5)))
  const words = text.split(/\s+/).filter(Boolean)
  const lines: string[] = []
  let line = ''
  for (const w of words) {
    const next = line ? `${line} ${w}` : w
    if (next.length <= perLine) {
      line = next
    } else {
      if (line) lines.push(line)
      line = w.length > perLine ? clip(w, perLine) : w
    }
  }
  if (line) lines.push(line)
  if (lines.length > maxLines) {
    const kept = lines.slice(0, maxLines)
    const last = kept[maxLines - 1] ?? ''
    kept[maxLines - 1] = Array.from(last).length < perLine ? `${last.replace(/[ ,.;:]+$/, '')}…` : clip(last, perLine)
    return kept
  }
  return lines
}

type T = { x: number; y: number; size: number; fill: string; weight?: number; anchor?: string }
const text = (s: string, o: T): string =>
  `<text x="${o.x}" y="${o.y}" font-size="${o.size}" font-weight="${o.weight ?? 400}" text-anchor="${o.anchor ?? 'start'}" font-family="${FONT}" style="fill:var(${o.fill})">${esc(s)}</text>`

const fill = (v: string): string => `style="fill:var(${v})"`

function node(s: SliceView, cx: number, cy: number): string {
  const tip = `<title>Slice ${esc(clip(s.id, 20))} · ${esc(clip(s.title, 120))}</title>`
  if (s.status === 'done') {
    return (
      `<g>${tip}<circle cx="${cx}" cy="${cy}" r="8" ${fill('--dA')}/>` +
      `<path d="M${cx - 3.5} ${cy} l2.5 2.6 l4.5 -5" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>`
    )
  }
  if (s.status === 'active') {
    return (
      `<g>${tip}<circle cx="${cx}" cy="${cy}" r="8" ${fill('--nA')} opacity="0.4">` +
      `<animate attributeName="r" values="8;15;8" dur="1.8s" repeatCount="indefinite"/>` +
      `<animate attributeName="opacity" values="0.5;0;0.5" dur="1.8s" repeatCount="indefinite"/></circle>` +
      `<circle cx="${cx}" cy="${cy}" r="8" ${fill('--nA')}/>` +
      `<path d="M${cx - 2.5} ${cy - 4} l6 4 l-6 4 z" fill="#fff"/></g>`
    )
  }
  return `<g>${tip}<circle cx="${cx}" cy="${cy}" r="7" fill="none" style="stroke:var(--xA)" stroke-width="1.5" stroke-dasharray="3 2.5"/></g>`
}

/** Header ring and the wave "metro line". Returns the markup and its height. */
function mapPart(f: FeatureView, curWave: number, waves: number[], width: number = W): { svg: string; h: number } {
  const done = f.slices.filter(s => s.status === 'done').length
  const total = Math.max(1, f.slices.length)
  const shown = windowOf(waves, curWave)
  const cellsOf = (w: number) => rowsOf(f.slices.filter(s => s.wave === w))
  const tallest = Math.max(1, ...shown.map(w => cellsOf(w).length))
  const isCut = shown.some(w => f.slices.filter(s => s.wave === w).length > MAX_ROWS)
  const R = 26
  const C = 2 * Math.PI * R
  const frac = done / total
  const waveNo = Math.max(1, waves.indexOf(curWave) + 1)
  const header =
    `<g transform="translate(36 38)">` +
    `<circle r="${R}" fill="none" style="stroke:var(--trk)" stroke-width="6"/>` +
    `<circle r="${R}" fill="none" style="stroke:var(--dA)" stroke-width="6" stroke-linecap="round" stroke-dasharray="${(C * frac).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90)"/>` +
    `<text text-anchor="middle" y="5" font-size="14" font-weight="600" font-family="${FONT}" style="fill:var(--dA)">${Math.round(frac * 100)}%</text></g>` +
    text(curWave < 0 ? 'All waves done' : `Wave ${waveNo} of ${waves.length}`, { x: 76, y: 32, size: 17, weight: 600, fill: curWave < 0 ? '--dA' : '--nA' }) +
    text(`${done} of ${f.slices.length} slices done`, { x: 76, y: 50, size: 12, fill: '--mut' })

  const padX = 26
  const step = shown.length > 1 ? Math.min(46, (width - padX * 2) / (shown.length - 1)) : 0
  const trackW = step * (shown.length - 1)
  const x0 = (width - trackW) / 2
  const top = 104
  const rowH = 24
  const baseY = top + (tallest - 1 + (isCut ? 1 : 0)) * rowH + 38

  let doneUpTo = x0
  for (const [i, w] of shown.entries()) {
    const cells = f.slices.filter(s => s.wave === w)
    if (cells.length && cells.every(s => s.status === 'done')) doneUpTo = x0 + i * step
  }
  let body =
    `<line x1="${x0}" y1="${top}" x2="${x0 + trackW}" y2="${top}" style="stroke:var(--trk)" stroke-width="2"/>` +
    (doneUpTo > x0 ? `<line x1="${x0}" y1="${top}" x2="${doneUpTo}" y2="${top}" style="stroke:var(--dA)" stroke-width="3" stroke-linecap="round"/>` : '')
  for (const [i, w] of shown.entries()) {
    const cx = x0 + i * step
    const isNow = w === curWave
    if (isNow) {
      body += `<rect x="${cx - 17}" y="${top - 22}" width="34" height="${baseY + 10 - (top - 22)}" rx="12" fill-opacity="0.55" style="stroke:var(--nA);fill:var(--nH)" stroke-opacity="0.6"/>`
    }
    const all = f.slices.filter(s => s.wave === w).length
    const vis = cellsOf(w)
    vis.forEach((s, j) => {
      body += node(s, cx, top + j * rowH)
    })
    if (all > vis.length) {
      body += text(`+${all - vis.length}`, { x: cx, y: top + vis.length * rowH - 2, size: 10, fill: '--mut', anchor: 'middle' })
    }
    body += text(`W${w}`, { x: cx, y: baseY, size: 11, weight: isNow ? 600 : 400, fill: isNow ? '--nA' : '--mut', anchor: 'middle' })
  }
  const here = shown.indexOf(curWave)
  if (here >= 0) {
    body += `<path d="M${x0 + here * step - 5} ${top - 34} h10 l-5 7 z" style="fill:var(--nA)"><animate attributeName="opacity" values="1;0.35;1" dur="1.8s" repeatCount="indefinite"/></path>`
  }
  const cut = shown.length < waves.length
  if (cut) {
    body += text(`Waves ${shown[0]}–${shown[shown.length - 1]} of ${waves.length}`, { x: width / 2, y: baseY + 20, size: 10, fill: '--mut', anchor: 'middle' })
  }
  return { svg: header + body, h: baseY + (cut ? 30 : 22) }
}

const pretty = (s: string): string => s.replace(/_/g, ' ')

/** Big "You are here" card: header strip, title, description, chips, dependencies. */
function hero(s: SliceView, f: FeatureView, y: number, x = 0, w = W): { svg: string; h: number } {
  const inner = w - 28
  const title = wrap(s.title, inner, 15, 3)
  const desc = wrap(s.description, inner, 12, 4)
  const also = f.currentIds.filter(id => id !== s.id)
  let cy = y + 28 + 24
  let body = ''
  title.forEach(line => {
    body += text(line, { x: x + 14, y: cy, size: 15, weight: 600, fill: '--nI' })
    cy += 20
  })
  cy += 2
  desc.forEach(line => {
    body += text(line, { x: x + 14, y: cy, size: 12, fill: '--nI' })
    cy += 17
  })
  // chips
  const chips = [`wave ${s.wave}`, s.kind, s.risk, pretty(s.phase)].filter(Boolean)
  let cx = x + 14
  cy += 6
  for (const c of chips) {
    const cw = Math.round(c.length * 6.4 + 18)
    if (cx + cw > x + w - 14) {
      cx = x + 14
      cy += 26
    }
    body += `<rect x="${cx}" y="${cy - 14}" width="${cw}" height="21" rx="10.5" style="fill:var(--nI)" fill-opacity="0.13"/>`
    body += text(c, { x: cx + cw / 2, y: cy, size: 11, fill: '--nI', anchor: 'middle' })
    cx += cw + 6
  }
  cy += 12
  if (s.dependsOn) {
    cy += 12
    body += text(`Needs ${s.dependsOn}`, { x: x + 14, y: cy, size: 11, fill: '--nI' })
  }
  if (also.length) {
    cy += 16
    body += text(`Also running: ${also.join(', ')}`, { x: x + 14, y: cy, size: 11, fill: '--nI' })
  }
  const h = cy + 14 - y
  const idx = f.slices.findIndex(c => c.id === s.id) + 1
  const card =
    `<g><title>Slice ${esc(s.id)} · ${esc(s.title)}</title>` +
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="14" ${fill('--nF')}/>` +
    `<path d="M${x} ${y + 28} V${y + 14} a14 14 0 0 1 14 -14 H${x + w - 14} a14 14 0 0 1 14 14 V${y + 28} Z" style="fill:var(--nA)" fill-opacity="0.35"/>` +
    text('You are here', { x: x + 14, y: y + 18, size: 12, weight: 600, fill: '--nI' }) +
    text(`slice ${s.id} · ${idx} of ${f.slices.length}`, { x: x + w - 14, y: y + 18, size: 12, fill: '--nI', anchor: 'end' }) +
    body + `</g>`
  return { svg: card, h }
}

/** A small side card for the previous or next slice. */
function small(label: string, s: SliceView | undefined, kind: 'd' | 'x', x: number, y: number, w: number, h: number): string {
  const f = `--${kind}F`
  const i = `--${kind}I`
  const inner = w - 24
  let body = text(s ? `${label} · slice ${s.id}` : label, { x: x + 12, y: y + 20, size: 11, weight: 600, fill: i })
  if (s) {
    wrap(s.title, inner, 12, 3).forEach((line, n) => {
      body += text(line, { x: x + 12, y: y + 40 + n * 16, size: 12, fill: i })
    })
  } else {
    body += text('—', { x: x + 12, y: y + 40, size: 12, fill: i })
  }
  const tip = s ? `<title>Slice ${esc(clip(s.id, 20))} · ${esc(clip(s.title, 120))}</title>` : ''
  return `<g>${tip}<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="12" ${fill(f)}${kind === 'x' ? ' fill-opacity="0.9"' : ''}/>${body}</g>`
}

// A desktop column is one "0" of the pane's font, a little over 8 px; the element's own
// max-width:100% trims any overshoot.
const COLUMN_PX = 8
const MAX_PX = 984

/**
 * The pixels to draw `source` at in a pane `columns` wide. An interactive Svg is an iframe on the
 * desktop, which never takes its content's size: without both numbers it stays 300x150.
 */
export function sizeFor(source: string, columns = 40): { width: number; height: number } {
  const [, w, h] = source.match(/viewBox="0 0 ([\d.]+) ([\d.]+)"/) ?? []
  const width = Math.min(MAX_PX, Math.max(160, Math.floor(columns * COLUMN_PX)))
  return { width, height: Math.ceil((width * Number(h ?? 1)) / Number(w ?? 1)) }
}

/** `wide` lays the map across the top and the three cards in a row (Done · You are here · Up next). */
export function buildMap(f: FeatureView, mode: ColorMode = 'auto', opts: { wide?: boolean } = {}): string {
  const waves = [...new Set(f.slices.map(s => s.wave))].sort((a, b) => a - b)
  const byId = new Map(f.slices.map(s => [s.id, s]))
  const current = f.currentIds.map(id => byId.get(id)).filter((s): s is SliceView => !!s)
  const curWave = current[0]?.wave ?? -1
  const prev = f.previousId ? byId.get(f.previousId) : undefined
  const next = f.nextId ? byId.get(f.nextId) : undefined
  const wide = opts.wide === true
  const width = wide ? W_WIDE : W

  const m = mapPart(f, curWave, waves, width)
  let y = m.h + 8
  let cards = ''
  const heroX = wide ? SIDE + GAP : 0
  const heroW = wide ? W_WIDE - 2 * (SIDE + GAP) : W
  let heroH = 0
  const hero0 = current[0]
  if (hero0) {
    const hc = hero(hero0, f, y, heroX, heroW)
    cards += hc.svg
    heroH = hc.h
  } else if (f.slices.length) {
    cards +=
      `<rect x="${heroX}" y="${y}" width="${heroW}" height="60" rx="14" ${fill('--dF')}/>` +
      text(`All ${f.slices.length} slices done`, { x: heroX + 14, y: y + 26, size: 15, weight: 600, fill: '--dI' }) +
      text('Ready to close out the feature.', { x: heroX + 14, y: y + 46, size: 12, fill: '--dI' })
    heroH = 60
  }
  const lines = (s: SliceView | undefined, w: number) => (s ? wrap(s.title, w - 24, 12, 3).length : 1)
  if (wide) {
    const sh = Math.max(heroH, 40 + Math.max(lines(prev, SIDE), lines(next, SIDE)) * 16)
    cards += small('Done', prev, 'd', 0, y, SIDE, sh) + small('Up next', next, 'x', W_WIDE - SIDE, y, SIDE, sh)
    y += sh + 4
  } else {
    if (heroH) y += heroH + 10
    const half = (W - 10) / 2
    const sh = 40 + Math.max(lines(prev, half), lines(next, half)) * 16
    cards += small('Done', prev, 'd', 0, y, half, sh) + small('Up next', next, 'x', half + 10, y, half, sh)
    y += sh + 4
  }

  const css =
    mode === 'day'
      ? `.p{${DAY}}`
      : mode === 'night'
        ? `.p{${NIGHT}}`
        : `.p{${DAY}}@media (prefers-color-scheme:dark){.p{${NIGHT}}}`
  // The viewBox carries the aspect; the drawn size comes from sizeFor() on the Svg element.
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${y}" width="100%" preserveAspectRatio="xMinYMin meet">` +
    `<style>${css}</style><g class="p">${m.svg}${cards.length ? `<g>${cards}</g>` : ''}</g></svg>`
  // The Svg element refuses markup over 131072 characters: drop the hover tooltips first.
  return svg.length > SVG_LIMIT ? svg.replace(/<title>[^<]*<\/title>/g, '') : svg
}
