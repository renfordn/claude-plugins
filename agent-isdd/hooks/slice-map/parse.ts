import type { FeatureView, SliceView } from '../../types'

const DONE = 'refactor_complete'

export function slugOf(cwd: string): string {
  return cwd
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

/** `**Key:** value`, also inline (`**Kind:** fix **Risk Tier:** standard`) or pipe-separated. */
function field(block: string, key: string): string {
  // Only lines that are field lines (start with a bold key), so prose mentioning "**Wave:**" is ignored.
  const re = new RegExp(`\\*\\*${key}:\\*\\*[ \\t]*([^*|\\n]*)`)
  for (const line of block.split('\n')) {
    if (!/^[\s>*-]*\*\*[^*\n]+:\*\*/.test(line)) continue
    const m = line.match(re)
    if (m) return (m[1] ?? '').trim()
  }
  return ''
}

function describe(block: string): string {
  const m = block.match(/^### Test Intent\s*\n+([\s\S]*?)(?=\n###|\n## |$)/m)
  const text = (m?.[1] ?? '').replace(/`/g, '').replace(/\s+/g, ' ').trim()
  return text.length > 240 ? text.slice(0, 237) + '...' : text
}

/** Natural order of two ids: 2 < 10, 22 < 22c < 23, 1.1 < 1.2 < 2.1. */
function natural(a: string, b: string): number {
  const ta = a.match(/\d+|[A-Za-z]+/g) ?? [a]
  const tb = b.match(/\d+|[A-Za-z]+/g) ?? [b]
  for (let i = 0; i < Math.max(ta.length, tb.length); i++) {
    const x = ta[i]
    const y = tb[i]
    if (x === undefined) return -1
    if (y === undefined) return 1
    const nx = /^\d/.test(x)
    const ny = /^\d/.test(y)
    const d = nx && ny ? Number(x) - Number(y) : x.localeCompare(y)
    if (d) return d
  }
  return 0
}

/** Sort key: wave, then the slice id. */
function order(a: SliceView, b: SliceView): number {
  return a.wave - b.wave || natural(a.id, b.id)
}

// `## Slice 7: title`, also `### Slice 1.1:`, `## Slice 22a-c (inserted late): title`.
const HEADING = /^([A-Za-z0-9][\w.-]*)[ \t]*(?:\([^)]*\))?[ \t]*:[ \t]*(.*)$/

export function parseTasks(md: string): { title: string; slices: SliceView[] } {
  const title = (md.match(/^# Tasks:\s*(.+)$/m)?.[1] ?? '').trim()
  const slices: SliceView[] = []
  for (const raw of md.split(/^#{2,4}[ \t]*Slice[ \t]+/m).slice(1)) {
    const m = (raw.split('\n', 1)[0] ?? '').match(HEADING)
    if (!m?.[1]) continue
    const wave = Number.parseInt(field(raw, 'Wave'), 10)
    slices.push({
      id: m[1],
      title: (m[2] ?? '').replace(/`/g, '').trim(),
      description: describe(raw),
      wave: Number.isFinite(wave) ? wave : 0,
      risk: field(raw, 'Risk Tier'),
      dependsOn: field(raw, 'Depends On').replace(/slices?\s+/gi, '').replace(/^\(?none\)?$/i, ''),
      kind: field(raw, 'Kind'),
      phase: '',
      status: 'pending',
    })
  }
  return { title, slices: slices.sort(order) }
}

/** impl-progress.json keys are upper-cased by impl_progress.py (22c -> 22C); so are these. */
export function parseProgress(json: string): Record<string, string> {
  try {
    const parsed = JSON.parse(json) as { slices?: Record<string, string> }
    return Object.fromEntries(Object.entries(parsed.slices ?? {}).map(([k, v]) => [k.toUpperCase(), v]))
  } catch {
    return {}
  }
}

// Fields workflow-state.md may also write without the leading "- " (see sdd_state.py BARE_FIELDS).
const BARE_FIELDS = new Set([
  'feature', 'title', 'slug', 'goal', 'date', 'track', 'current phase', 'previous phase',
  'workflow status', 'pause reason', 'next action', 'implementation requested', 'recap',
  'risk', 'risk reason', 'implementation mode', 'approval hash', 'review fallback',
])
const BULLET = /^\s*[-*]\s*([A-Za-z][A-Za-z /]+?):\s*(.*\S)?\s*$/
const BARE = /^([A-Za-z][A-Za-z /]+?):\s*(.*\S)?\s*$/

/** The first value of `key` in a workflow-state.md, matching sdd_state.match_field. */
export function stateField(md: string, key: string): string {
  const want = key.toLowerCase()
  for (const line of md.split('\n')) {
    let m = line.match(BULLET)
    if (!m) {
      m = line.match(BARE)
      if (!m || !BARE_FIELDS.has((m[1] ?? '').trim().toLowerCase())) continue
    }
    if ((m[1] ?? '').trim().toLowerCase() === want) return (m[2] ?? '').trim()
  }
  return ''
}

/** A feature the pane should offer: it has state, and its Workflow Status is not Complete. */
export function isActiveState(md: string): boolean {
  return md.trim() !== '' && stateField(md, 'Workflow Status').toLowerCase() !== 'complete'
}

export function buildFeature(input: {
  slug: string
  tasks: string
  progress: string
  state: string
  updatedAt: number
}): FeatureView {
  const { title, slices } = parseTasks(input.tasks)
  const phases = parseProgress(input.progress)
  for (const s of slices) {
    s.phase = phases[s.id.toUpperCase()] ?? ''
    s.status = s.phase === DONE ? 'done' : s.phase ? 'active' : 'pending'
  }
  // progress is only fed by agent reports, so earlier waves can be missing from it:
  // anything in a wave below the earliest active wave (or the latest done wave) is done.
  const seen = slices.filter(s => s.status !== 'pending')
  const activeWaves = seen.filter(s => s.status === 'active').map(s => s.wave)
  const floor = activeWaves.length ? Math.min(...activeWaves) : Math.max(-1, ...seen.map(s => s.wave))
  for (const s of slices) {
    if (s.status === 'pending' && s.wave < floor) {
      s.status = 'done'
      s.phase = 'assumed done'
    }
  }
  const active = slices.filter(s => s.status === 'active')
  const firstPending = slices.find(s => s.status === 'pending')
  const current = active.length ? active : firstPending ? [firstPending] : []
  const ids = new Set(current.map(s => s.id))
  const firstIdx = current[0] ? slices.indexOf(current[0]) : slices.length
  const previous = [...slices.slice(0, firstIdx)].reverse().find(s => s.status === 'done')
  const next = slices.find(s => s.status === 'pending' && !ids.has(s.id))
  return {
    slug: input.slug,
    title: title || stateField(input.state, 'Title') || input.slug,
    phase: stateField(input.state, 'Current Phase'),
    slices,
    currentIds: current.map(s => s.id),
    previousId: previous?.id ?? null,
    nextId: next?.id ?? null,
    updatedAt: input.updatedAt,
  }
}
