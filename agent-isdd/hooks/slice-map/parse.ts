import type { FeatureView, SliceView } from '../../types'

const DONE = 'refactor_complete'

export function slugOf(cwd: string): string {
  return cwd
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

function field(block: string, key: string): string {
  const m = block.match(new RegExp(`^\\*\\*${key}:\\*\\*[ \\t]*(.*)$`, 'm'))
  return (m?.[1] ?? '').trim()
}

function describe(block: string): string {
  const m = block.match(/^### Test Intent\s*\n+([\s\S]*?)(?=\n###|\n## |$)/m)
  const text = (m?.[1] ?? '').replace(/`/g, '').replace(/\s+/g, ' ').trim()
  return text.length > 240 ? text.slice(0, 237) + '...' : text
}

/** Sort key: wave, then the slice number, then any letter suffix (22 < 22c < 23). */
function order(a: SliceView, b: SliceView): number {
  if (a.wave !== b.wave) return a.wave - b.wave
  const [, an = '0', as = ''] = a.id.match(/^(\d+)(.*)$/) ?? []
  const [, bn = '0', bs = ''] = b.id.match(/^(\d+)(.*)$/) ?? []
  return Number(an) - Number(bn) || as.localeCompare(bs)
}

export function parseTasks(md: string): { title: string; slices: SliceView[] } {
  const title = (md.match(/^# Tasks:\s*(.+)$/m)?.[1] ?? '').trim()
  const parts = md.split(/^## Slice /m).slice(1)
  const slices = parts.map((raw): SliceView => {
    const head = raw.split('\n', 1)[0] ?? ''
    const m = head.match(/^(\w+):\s*(.*)$/)
    const wave = Number.parseInt(field(raw, 'Wave'), 10)
    return {
      id: m?.[1] ?? head.trim(),
      title: (m?.[2] ?? head).replace(/`/g, '').trim(),
      description: describe(raw),
      wave: Number.isFinite(wave) ? wave : 0,
      risk: field(raw, 'Risk Tier'),
      dependsOn: field(raw, 'Depends On').replace(/slices?\s+/gi, '').replace(/^\(?none\)?$/i, ''),
      kind: field(raw, 'Kind'),
      phase: '',
      status: 'pending',
    }
  })
  return { title, slices: slices.sort(order) }
}

export function parseProgress(json: string): Record<string, string> {
  try {
    const parsed = JSON.parse(json) as { slices?: Record<string, string> }
    return parsed.slices ?? {}
  } catch {
    return {}
  }
}

export function stateField(md: string, key: string): string {
  const m = md.match(new RegExp(`^- ${key}:[ \\t]*(.*)$`, 'm'))
  return (m?.[1] ?? '').trim()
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
    s.phase = phases[s.id] ?? ''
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
  const lastCur = current[current.length - 1]
  const lastIdx = lastCur ? slices.indexOf(lastCur) : slices.length
  const previous = [...slices.slice(0, firstIdx)].reverse().find(s => s.status === 'done')
  const next = slices.slice(lastIdx + 1).find(s => s.status === 'pending' && !ids.has(s.id))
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
