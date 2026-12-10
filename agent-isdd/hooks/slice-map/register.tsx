import { atom, read, update } from 'claude-code'
import type { Register } from 'claude-code'

import type { FeatureView, SliceMapView, SliceView } from '../../types'
import { buildFeature, slugOf, stateField } from './parse'
import { buildMap } from './svg'
import type { ColorMode } from './svg'

const PANE = 'slice-map'
const EMPTY: SliceMapView = { feature: null, featureCount: 0, note: 'Looking for an isdd feature…' }

// Change the tag when SliceMapView's fields change: older stored values are declined.
const view = atom({ plugin: 'agent-isdd', key: 'sliceMapView' } as const, EMPTY, { shape: 'view-1' })
const pick = atom({ plugin: 'agent-isdd', key: 'sliceMapPick' } as const, 0, { shape: 'pick-1' })

const SCAN_MS = 30_000
const POLL_MS = 3_000

type Candidate = { dir: string; slug: string; mtime: number }

// Module variables start over on a reload; the atoms above survive it.
const S = {
  cwd: '',
  root: '',
  note: '',
  mode: 'auto' as ColorMode,
  candidates: [] as Candidate[],
  scannedAt: 0,
  lastJson: '',
  isBusy: false,
}

async function text($: any, path: string): Promise<string> {
  try {
    return (await $.fs.read(path)) as string
  } catch {
    return ''
  }
}

async function mtime($: any, path: string): Promise<number> {
  try {
    return (await $.fs.stat(path)).mtimeMs as number
  } catch {
    return 0
  }
}

/** Same slug rule as hooks/sdd_memory.py project_slug: the git toplevel, non-alphanumerics to "-". */
async function repoRoot($: any, cwd: string): Promise<string> {
  let dir = cwd
  for (let i = 0; i < 40 && dir && dir !== '/'; i++) {
    if (await $.fs.exists(`${dir}/.git`)) return dir
    dir = dir.slice(0, dir.lastIndexOf('/')) || '/'
  }
  return cwd
}

async function scan($: any): Promise<void> {
  // Same store as the rest of agent-isdd: the shared_memory_root option, else the plugin data dir.
  const data = ((await $.env.get('CLAUDE_PLUGIN_DATA')) ?? '').trim()
  const root = S.root || data
  if (!root) {
    S.candidates = []
    S.note = 'Set the shared_memory_root option so the pane can find your specs.'
    return
  }
  S.note = ''
  const base = `${root}/sdd-memory`
  let projects: string[] = []
  try {
    const entries = (await $.fs.list(base)) as { name: string; kind: string }[]
    projects = entries.filter(e => e.kind === 'dir').map(e => e.name)
  } catch {
    S.candidates = []
    return
  }
  const mine = S.cwd ? slugOf(await repoRoot($, S.cwd)) : ''
  const scoped = mine ? projects.filter(p => p === mine || p.startsWith(`${mine}-`)) : []
  const found: Candidate[] = []
  await Promise.all(
    (scoped.length ? scoped : projects).map(async project => {
      let features: { name: string; kind: string }[] = []
      try {
        features = await $.fs.list(`${base}/${project}/spec`)
      } catch {
        return
      }
      await Promise.all(
        features
          .filter(f => f.kind === 'dir')
          .map(async f => {
            const dir = `${base}/${project}/spec/${f.name}`
            const state = await text($, `${dir}/workflow-state.md`)
            if (!state || stateField(state, 'Workflow Status') === 'Complete') return
            if (!(await $.fs.exists(`${dir}/tasks/tasks.md`))) return
            const t = Math.max(await mtime($, `${dir}/impl-progress.json`), await mtime($, `${dir}/workflow-state.md`))
            found.push({ dir, slug: f.name, mtime: t })
          }),
      )
    }),
  )
  S.candidates = found.sort((a, b) => b.mtime - a.mtime)
}

async function refresh($: any): Promise<void> {
  if (S.isBusy) return
  S.isBusy = true
  try {
    const now = (await $.clock.now()) as number
    if (now - S.scannedAt > SCAN_MS) {
      await scan($)
      S.scannedAt = now
    }
    const index = Math.min(await read($, pick), Math.max(0, S.candidates.length - 1))
    const chosen = S.candidates[index]
    let next: SliceMapView
    if (!chosen) {
      next = { feature: null, featureCount: 0, note: S.note || 'No active isdd feature with a tasks.md found.' }
    } else {
      const [tasks, progress, state, t] = await Promise.all([
        text($, `${chosen.dir}/tasks/tasks.md`),
        text($, `${chosen.dir}/impl-progress.json`),
        text($, `${chosen.dir}/workflow-state.md`),
        mtime($, `${chosen.dir}/impl-progress.json`),
      ])
      const feature: FeatureView = buildFeature({ slug: chosen.slug, tasks, progress, state, updatedAt: t })
      next = { feature, featureCount: S.candidates.length, note: '' }
    }
    const json = JSON.stringify(next)
    if (json !== S.lastJson) {
      S.lastJson = json
      await update($, view, () => next)
    }
  } finally {
    S.isBusy = false
  }
}

async function cycle($: any, step: number): Promise<void> {
  const n = Math.max(1, S.candidates.length)
  await update($, pick, i => (i + step + n) % n)
  S.lastJson = ''
  await refresh($)
}

export const register: Register = (on, options) => {
  const mode = String((options as Record<string, unknown>)?.slice_map_color_mode ?? 'auto')
  S.mode = mode === 'day' || mode === 'night' ? mode : 'auto'
  S.root = String((options as Record<string, unknown>)?.shared_memory_root ?? '').trim()

  on('session.start', async ($, e, next) => {
    S.cwd = (e as { cwd?: string }).cwd ?? ''
    await $.command.register({ name: 'slices', description: 'Show the slice/wave map for the active isdd feature' })
    void $.ui.open({ id: PANE, title: 'Slice map' })
    void refresh($)
    $.clock.every(POLL_MS, () => refresh($))
    return next(e)
  })

  on('command.run', { command: 'slices' }, async $ => {
    const opened = await $.ui.open({ id: PANE, title: 'Slice map' })
    S.lastJson = ''
    void refresh($)
    return {
      text: opened.isPlaced
        ? 'Slice map opened.'
        : `The slice map could not be drawn here: ${opened.reason ?? 'no surface placed it'}.`,
    }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const ui = $.ui.resolve(e)
    const { Box, Text, Button, Progress } = ui
    const Svg = e.surface !== 'terminal' && 'Svg' in ui ? ui.Svg : undefined
    const model = await read($, view)
    const f = model.feature
    if (!f) return <Text dimColor>{model.note}</Text>

    const byId = new Map(f.slices.map(s => [s.id, s]))
    const current = f.currentIds.map(id => byId.get(id)).filter((s): s is SliceView => !!s)
    const prev = f.previousId ? byId.get(f.previousId) : undefined
    const nxt = f.nextId ? byId.get(f.nextId) : undefined
    const done = f.slices.filter(s => s.status === 'done').length
    const waves = [...new Set(f.slices.map(s => s.wave))].sort((a, b) => a - b)
    const curWave = current[0]?.wave ?? waves[waves.length - 1] ?? 0

    const card = (label: string, s: SliceView | undefined, color: string, key: string) => (
      <Box key={key} flexDirection="column" borderStyle="round" borderColor={color} paddingX={1}>
        <Text bold color={color}>
          {label}
          {s ? ` · Slice ${s.id} · Wave ${s.wave}` : ''}
        </Text>
        {s ? (
          <Box flexDirection="column">
            <Text bold>{s.title}</Text>
            {s.description !== '' && <Text dimColor>{s.description}</Text>}
            <Text dimColor>
              {[s.kind, s.risk, s.phase].filter(Boolean).join(' · ')}
            </Text>
          </Box>
        ) : (
          <Text dimColor>—</Text>
        )}
      </Box>
    )

    return (
      <Box flexDirection="column" gap={1}>
        {Svg ? (
          <Box flexDirection="column">
            <Svg source={buildMap(f, S.mode)} alt={`Wave ${waves.indexOf(curWave) + 1} of ${waves.length}, ${done} of ${f.slices.length} slices done`} width={320} isInteractive />
            <Text dimColor>{f.title}</Text>
          </Box>
        ) : (
          <Box flexDirection="column" gap={1}>
            <Box flexDirection="column">
              <Text bold>
                ▸ Wave {waves.indexOf(curWave) + 1}/{waves.length} · Slice {done}/{f.slices.length} done
              </Text>
              <Text dimColor>{f.title}</Text>
              <Progress label="Progress" value={f.slices.length ? done / f.slices.length : 0} valueText={`${done}/${f.slices.length}`} color="success" />
            </Box>
            <Box flexDirection="column">
              {waves.map(w => {
                const inWave = f.slices.filter(s => s.wave === w)
                return (
                  <Text key={`w${w}`} bold={w === curWave}>
                    {w === curWave ? '▶' : ' '} W{w}{' '}
                    {inWave.map(s =>
                      s.status === 'done' ? (
                        <Text color="success">■</Text>
                      ) : s.status === 'active' ? (
                        <Text color="warning">▶</Text>
                      ) : (
                        <Text dimColor>□</Text>
                      ),
                    )}
                  </Text>
                )
              })}
            </Box>
          </Box>
        )}

        {!Svg && (
          <Box flexDirection="column" gap={1}>
        {card('✅ Previous', prev, 'success', 'prev')}
        {current.length > 1 ? (
          <Box flexDirection="column" gap={1}>
            {current.map(s => card('▶ Now (parallel)', s, 'warning', `now${s.id}`))}
          </Box>
        ) : (
          card('▶ Now', current[0], 'warning', 'now')
        )}
        {card('○ Next', nxt, 'subtle', 'next')}
          </Box>
        )}

        {model.featureCount > 1 && (
          <Box gap={1}>
            <Button key="prevf" onPress={() => void cycle($, -1)}>◀</Button>
            <Text dimColor>{f.slug} · {model.featureCount} active features</Text>
            <Button key="nextf" onPress={() => void cycle($, 1)}>▶</Button>
          </Box>
        )}
      </Box>
    )
  })
}
