import type { FeatureView, SliceView } from '../../types'

export type ColorMode = 'auto' | 'day' | 'night'

// Palette 7 "Dusk": teal-grey (done), coral (now), mauve (next).
const DAY = '--ink:#2d2b33;--mut:#7a7885;--trk:#e3dfd6;--dF:#c9e6e3;--dI:#1f4f4b;--dA:#6fbfb8;--nF:#fbc6b8;--nI:#6a2f1f;--nA:#ef8f77;--nH:#fde0d6;--xF:#dfcbe6;--xI:#50346a;--xA:#b690c8'
const NIGHT = '--ink:#ece9f5;--mut:#9a97ab;--trk:#2c2b38;--dF:#243f3e;--dI:#cdeeeb;--dA:#7dcdc6;--nF:#4a2f2b;--nI:#fcd9cf;--nA:#f4a08a;--nH:#6a3d34;--xF:#382f4a;--xI:#e6d6ee;--xA:#b99ccc'

const W = 320
const FONT = 'system-ui,-apple-system,sans-serif'

const esc = (s: string): string =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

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
      line = w.length > perLine ? `${w.slice(0, perLine - 1)}…` : w
    }
  }
  if (line) lines.push(line)
  if (lines.length > maxLines) {
    const kept = lines.slice(0, maxLines)
    const last = kept[maxLines - 1] ?? ''
    kept[maxLines - 1] = `${last.slice(0, Math.max(1, perLine - 1)).replace(/[ ,.;:]+$/, '')}…`
    return kept
  }
  return lines
}

type T = { x: number; y: number; size: number; fill: string; weight?: number; anchor?: string }
const text = (s: string, o: T): string =>
  `<text x="${o.x}" y="${o.y}" font-size="${o.size}" font-weight="${o.weight ?? 400}" text-anchor="${o.anchor ?? 'start'}" font-family="${FONT}" style="fill:var(${o.fill})">${esc(s)}</text>`

const fill = (v: string): string => `style="fill:var(${v})"`

function node(s: SliceView, cx: number, cy: number): string {
  const tip = `<title>Slice ${esc(s.id)} · ${esc(s.title)}</title>`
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
function mapPart(f: FeatureView, curWave: number, waves: number[]): { svg: string; h: number } {
  const done = f.slices.filter(s => s.status === 'done').length
  const total = Math.max(1, f.slices.length)
  const tallest = Math.max(1, ...waves.map(w => f.slices.filter(s => s.wave === w).length))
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
  const step = waves.length > 1 ? Math.min(46, (W - padX * 2) / (waves.length - 1)) : 0
  const trackW = step * (waves.length - 1)
  const x0 = (W - trackW) / 2
  const top = 104
  const rowH = 24
  const baseY = top + (tallest - 1) * rowH + 38

  let doneUpTo = x0
  for (const [i, w] of waves.entries()) {
    const cells = f.slices.filter(s => s.wave === w)
    if (cells.length && cells.every(s => s.status === 'done')) doneUpTo = x0 + i * step
  }
  let body =
    `<line x1="${x0}" y1="${top}" x2="${x0 + trackW}" y2="${top}" style="stroke:var(--trk)" stroke-width="2"/>` +
    (doneUpTo > x0 ? `<line x1="${x0}" y1="${top}" x2="${doneUpTo}" y2="${top}" style="stroke:var(--dA)" stroke-width="3" stroke-linecap="round"/>` : '')
  for (const [i, w] of waves.entries()) {
    const cx = x0 + i * step
    const isNow = w === curWave
    if (isNow) {
      body += `<rect x="${cx - 17}" y="${top - 22}" width="34" height="${baseY + 10 - (top - 22)}" rx="12" fill-opacity="0.55" style="stroke:var(--nA);fill:var(--nH)" stroke-opacity="0.6"/>`
    }
    f.slices.filter(s => s.wave === w).forEach((s, j) => {
      body += node(s, cx, top + j * rowH)
    })
    body += text(`W${w}`, { x: cx, y: baseY, size: 11, weight: isNow ? 600 : 400, fill: isNow ? '--nA' : '--mut', anchor: 'middle' })
  }
  const here = waves.indexOf(curWave)
  if (here >= 0) {
    body += `<path d="M${x0 + here * step - 5} ${top - 34} h10 l-5 7 z" style="fill:var(--nA)"><animate attributeName="opacity" values="1;0.35;1" dur="1.8s" repeatCount="indefinite"/></path>`
  }
  return { svg: header + body, h: baseY + 22 }
}

const pretty = (s: string): string => s.replace(/_/g, ' ')

/** Big "You are here" card: header strip, title, description, chips, dependencies. */
function hero(s: SliceView, f: FeatureView, y: number): { svg: string; h: number } {
  const x = 0
  const w = W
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
  const tip = s ? `<title>Slice ${esc(s.id)} · ${esc(s.title)}</title>` : ''
  return `<g>${tip}<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="12" ${fill(f)}${kind === 'x' ? ' fill-opacity="0.9"' : ''}/>${body}</g>`
}

export function buildMap(f: FeatureView, mode: ColorMode = 'auto'): string {
  const waves = [...new Set(f.slices.map(s => s.wave))].sort((a, b) => a - b)
  const byId = new Map(f.slices.map(s => [s.id, s]))
  const current = f.currentIds.map(id => byId.get(id)).filter((s): s is SliceView => !!s)
  const curWave = current[0]?.wave ?? -1
  const prev = f.previousId ? byId.get(f.previousId) : undefined
  const next = f.nextId ? byId.get(f.nextId) : undefined

  const m = mapPart(f, curWave, waves)
  let y = m.h + 8
  let cards = ''
  const hero0 = current[0]
  if (hero0) {
    const hc = hero(hero0, f, y)
    cards += hc.svg
    y += hc.h + 10
  } else if (f.slices.length) {
    cards +=
      `<rect x="0" y="${y}" width="${W}" height="60" rx="14" ${fill('--dF')}/>` +
      text(`All ${f.slices.length} slices done`, { x: 14, y: y + 26, size: 15, weight: 600, fill: '--dI' }) +
      text('Ready to close out the feature.', { x: 14, y: y + 46, size: 12, fill: '--dI' })
    y += 70
  }
  const half = (W - 10) / 2
  const lines = (s?: SliceView) => (s ? wrap(s.title, half - 24, 12, 3).length : 1)
  const sh = 40 + Math.max(lines(prev), lines(next)) * 16
  cards += small('Done', prev, 'd', 0, y, half, sh) + small('Up next', next, 'x', half + 10, y, half, sh)
  y += sh + 4

  const css =
    mode === 'day'
      ? `.p{${DAY}}`
      : mode === 'night'
        ? `.p{${NIGHT}}`
        : `.p{${DAY}}@media (prefers-color-scheme:dark){.p{${NIGHT}}}`
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${y}" width="${W}" height="${y}">` +
    `<style>${css}</style><g class="p">${m.svg}${cards.length ? `<g>${cards}</g>` : ''}</g></svg>`
  )
}
