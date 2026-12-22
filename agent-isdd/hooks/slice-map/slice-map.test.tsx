import { expect, test } from 'claude-code/testing'

import { buildFeature, isActiveState, parseTasks, slugOf, stateField } from './parse'
import { buildMap, clip, wrap } from './svg'

const TASKS = `# Tasks: Demo feature

## Slice 1: Add the index

**Kind:** feature
**Risk Tier:** standard
**Depends On:** (none)
**Wave:** 0

### Test Intent
Index groups jobs by key.

### Validation Target
pytest

## Slice 2: Wire the index

**Kind:** fix
**Risk Tier:** high-risk
**Depends On:** 1, 2
**Wave:** 1

### Test Intent
Wiring records into the index.

## Slice 3: Show the count

**Kind:** feature
**Risk Tier:** standard
**Wave:** 1

### Test Intent
Count appears on Home.

## Slice 4: Docs
**Wave:** 2
`

const build = (progress: Record<string, string>) =>
  buildFeature({ slug: 'demo', tasks: TASKS, progress: JSON.stringify({ slices: progress }), state: '- Current Phase: Implementation', updatedAt: 0 })

test('first pending slice is current when nothing has started', () => {
  const f = build({})
  expect(f.currentIds).toEqual(['1'])
  expect(f.previousId).toBe(null)
  expect(f.nextId).toBe('2')
  expect(f.slices[0]?.description).toBe('Index groups jobs by key.')
  expect(f.slices[1]?.risk).toBe('high-risk')
})

test('active slice is current, done is previous, pending is next', () => {
  const f = build({ '1': 'refactor_complete', '2': 'green_pause' })
  expect(f.currentIds).toEqual(['2'])
  expect(f.previousId).toBe('1')
  expect(f.nextId).toBe('3')
})

test('parallel active slices in a wave are all current', () => {
  const f = build({ '1': 'refactor_complete', '2': 'red', '3': 'green_pause' })
  expect(f.currentIds).toEqual(['2', '3'])
  expect(f.nextId).toBe('4')
})

test('all done leaves no current or next', () => {
  const f = build({ '1': 'refactor_complete', '2': 'refactor_complete', '3': 'refactor_complete', '4': 'refactor_complete' })
  expect(f.currentIds).toEqual([])
  expect(f.nextId).toBe(null)
  expect(f.previousId).toBe('4')
})

const PANE = {
  plugin: 'agent-isdd',
  component: 'Pane',
  requestId: 'slice-map',
  props: { title: 'Slices', isFocused: false, bodyColumns: 50, placement: 'dock', scroll: { offset: 0, bodyRows: 40 }, view: {} },
} as const

const seed = (on: any) => {
  const model = { feature: build({ '1': 'refactor_complete', '2': 'green_pause' }), featureCount: 1, note: '' }
  on('state.get', () => ({ value: { value: { shape: 'view-1', value: model }, version: 1 } }))
}

test('the terminal pane draws previous, now and next as text', async ($, on) => {
  seed(on)
  const ui = await $.ui.mount({ ...PANE, surface: 'terminal' })
  expect(await ui.find({ type: 'Text', text: /Wire the index/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /Add the index/ })).toBeTruthy()
  expect(await ui.find({ type: 'Text', text: /Show the count/ })).toBeTruthy()
  await ui.unmount()
})

test('the desktop pane draws the map as one Svg that scales to the pane, stacked when narrow', async ($, on) => {
  seed(on)
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  const svg = await ui.find({ type: 'Svg' })
  expect(svg).toBeTruthy()
  // Both sizes, in the drawing's own aspect: the desktop frame is 300x150 px without them,
  // and a tall drawing letterboxed into that is a thumbnail.
  const [, vw, vh] = String(svg?.props.source).match(/viewBox="0 0 (\d+) (\d+)"/) ?? []
  expect(svg?.props.width).toBe(400)
  expect(svg?.props.height).toBe(Math.ceil((400 * Number(vh)) / Number(vw)))
  expect(String(svg?.props.source)).toContain('viewBox="0 0 320 ')
  await ui.unmount()
})

test('a wide desktop pane gets the wide layout; a minimized widget never does', async ($, on) => {
  seed(on)
  const wide = await $.ui.mount({ ...PANE, surface: 'desktop', props: { ...PANE.props, bodyColumns: 90 } })
  const drawn = await wide.find({ type: 'Svg' })
  expect(String(drawn?.props.source)).toContain('viewBox="0 0 656 ')
  expect(drawn?.props.width).toBe(720)
  await wide.unmount()
  const widget = await $.ui.mount({ ...PANE, surface: 'desktop', props: { ...PANE.props, bodyColumns: 90, placement: 'widget' } })
  expect(String((await widget.find({ type: 'Svg' }))?.props.source)).toContain('viewBox="0 0 320 ')
  await widget.unmount()
})

test('slices in waves before the earliest active wave count as done', () => {
  const f = build({ '3': 'red' })
  expect(f.slices.find(s => s.id === '1')?.status).toBe('done')
  expect(f.slices.find(s => s.id === '2')?.status).toBe('pending')
  expect(f.currentIds).toEqual(['3'])
  expect(f.previousId).toBe('1')
})

test('depends-on is kept, and "(none)" is empty', () => {
  const f = build({})
  expect(f.slices.find(s => s.id === '2')?.dependsOn).toBe('1, 2')
  expect(f.slices.find(s => s.id === '1')?.dependsOn).toBe('')
})

test('wrap breaks on words and ellipsises past the line limit', () => {
  expect(wrap('one two three four five six seven', 60, 12, 2).length).toBeLessThanOrEqual(2)
  const lines = wrap('alpha beta gamma delta epsilon zeta eta theta iota', 60, 12, 2)
  expect(lines[1]?.endsWith('…')).toBe(true)
})

test('the map is one SVG with the current slice, both palettes in auto, one when forced', () => {
  const f = build({ '1': 'refactor_complete', '2': 'green_pause' })
  const auto = buildMap(f, 'auto')
  expect(auto.startsWith('<svg')).toBe(true)
  expect(auto).toContain('Wire the index')
  expect(auto).toContain('prefers-color-scheme:dark')
  expect(buildMap(f, 'day')).not.toContain('prefers-color-scheme')
  expect(buildMap(build({ '1': 'refactor_complete', '2': 'refactor_complete', '3': 'refactor_complete', '4': 'refactor_complete' }), 'night')).toContain('<svg')
})

test('the root scales to its slot: width 100%, no height, the viewBox carrying the aspect', () => {
  const f = build({ '1': 'refactor_complete', '2': 'green_pause' })
  for (const wide of [false, true]) {
    const root = buildMap(f, 'auto', { wide }).match(/^<svg[^>]*>/)?.[0] ?? ''
    expect(root).toContain('width="100%"')
    expect(root).not.toContain('height=')
    expect(root).toMatch(/viewBox="0 0 \d+ \d+"/)
  }
})

test('the wide layout puts Done, You are here and Up next in one row across 656', () => {
  const f = build({ '1': 'refactor_complete', '2': 'green_pause' })
  const svg = buildMap(f, 'auto', { wide: true })
  expect(svg).toContain('viewBox="0 0 656 ')
  // Side cards at the edges, the hero between them, all on one row and of one height.
  const card = (x: number) => svg.match(new RegExp(`<rect x="${x}" y="([\\d.]+)" width="(\\d+)" height="([\\d.]+)"`))?.slice(1)
  const [left, mid, right] = [card(0), card(168), card(496)]
  expect(left && mid && right).toBeTruthy()
  expect(left?.[1]).toBe('160')
  expect(mid?.[1]).toBe('320')
  expect(left?.[0]).toBe(mid?.[0])
  expect(right?.[0]).toBe(mid?.[0])
  expect(left?.[2]).toBe(mid?.[2])
  expect(right?.[2]).toBe(mid?.[2])
  expect(svg).toContain('Done · slice 1')
  expect(svg).toContain('Up next · slice 3')
  // Every card ends inside the drawing.
  const h = Number(svg.match(/viewBox="0 0 656 (\d+)"/)?.[1])
  for (const m of svg.matchAll(/<rect x="(\d+)" y="([\d.]+)" width="(\d+)" height="([\d.]+)"/g)) {
    expect(Number(m[1]) + Number(m[3])).toBeLessThanOrEqual(656)
    expect(Number(m[2]) + Number(m[4])).toBeLessThanOrEqual(h)
  }
  // A finished feature keeps the row.
  const done = buildMap(build({ '1': 'refactor_complete', '2': 'refactor_complete', '3': 'refactor_complete', '4': 'refactor_complete' }), 'auto', { wide: true })
  expect(done).toContain('All 4 slices done')
  expect(done).toContain('<rect x="168" y=')
})

test('no tag in the SVG repeats an attribute (it would not parse)', () => {
  const f = build({ '1': 'refactor_complete', '2': 'green_pause' })
  for (const mode of ['auto', 'day', 'night'] as const) {
    for (const tag of (buildMap(f, mode) + buildMap(f, mode, { wide: true })).match(/<[a-zA-Z][^>]*>/g) ?? []) {
      const names = [...tag.matchAll(/\s([a-zA-Z:-]+)="/g)].map(m => m[1])
      expect(new Set(names).size).toBe(names.length)
    }
  }
})

test('a finished feature says so instead of showing a current slice', () => {
  const all = { '1': 'refactor_complete', '2': 'refactor_complete', '3': 'refactor_complete', '4': 'refactor_complete' }
  const svg = buildMap(build(all), 'auto')
  expect(svg).toContain('All 4 slices done')
  expect(svg).toContain('All waves done')
  expect(svg).not.toContain('You are here')
})

const feature = (tasks: string, progress: Record<string, string> = {}) =>
  buildFeature({ slug: 'f', tasks, progress: JSON.stringify({ slices: progress }), state: '', updatedAt: 0 })

test('workflow state: bullet and bare fields, any case, like sdd_state.match_field', () => {
  expect(isActiveState('- Workflow Status: In Progress\n')).toBe(true)
  expect(isActiveState('- Workflow Status: Complete\n')).toBe(false)
  expect(isActiveState('Workflow Status: Complete\n')).toBe(false)
  expect(isActiveState('* Workflow Status: complete\n')).toBe(false)
  expect(isActiveState('')).toBe(false)
  expect(stateField('Current Phase: Design\nNote: Workflow Status: Complete', 'Workflow Status')).toBe('')
  expect(stateField('# T\n\n- Current Phase: Implementation\n', 'current phase')).toBe('Implementation')
})

test('lettered ids match the upper-cased keys impl_progress.py writes, and sort 22 < 22c < 23', () => {
  const f = feature('## Slice 23: c\n**Wave:** 1\n\n## Slice 22c: b\n**Wave:** 1\n\n## Slice 22: a\n**Wave:** 1\n', { '22': 'refactor_complete', '22C': 'refactor_complete' })
  expect(f.slices.map(s => s.id)).toEqual(['22', '22c', '23'])
  expect(f.slices.map(s => s.status)).toEqual(['done', 'done', 'pending'])
  expect(f.currentIds).toEqual(['23'])
})

test('slice headings: h3, dotted ids, a note before the colon; prose headings are skipped', () => {
  const f = parseTasks('### Slice 1.1: First\n**Wave:** 0\n\n## Slice 22a-c (inserted late): Middle\n**Wave:** 1\n\n## Slice order\nnot a slice\n\n## Slices overview\n')
  expect(f.slices.map(s => [s.id, s.title])).toEqual([['1.1', 'First'], ['22a-c', 'Middle']])
})

test('inline and pipe-separated fields stop at the next field', () => {
  const f = parseTasks('## Slice 1: x\n**Kind:** fix **Risk Tier:** standard | **Wave:** 2\n')
  expect(f.slices[0]).toMatchObject({ kind: 'fix', risk: 'standard', wave: 2 })
})

test('up next is the first pending slice, even one earlier in the same wave as the running slice', () => {
  const f = feature('## Slice 22c: a\n**Wave:** 1\n\n## Slice 23: b\n**Wave:** 1\n\n## Slice 24: c\n**Wave:** 2\n', { '23': 'green_pause' })
  expect(f.currentIds).toEqual(['23'])
  expect(f.nextId).toBe('22c')
})

test('markup in a title, description or dependency is escaped in the SVG', () => {
  const f = feature('## Slice 1: a & <b> "c"\n**Depends On:** x<y\n**Wave:** 0\n\n### Test Intent\nuses <script>alert(1)</script> & more\n')
  const svg = buildMap(f, 'auto')
  expect(svg).toContain('a &amp; &lt;b&gt; &quot;c&quot;')
  expect(svg).not.toContain('<script')
  expect(svg).not.toContain('<b>')
})

test('very many waves and very tall waves stay inside the Svg size limit and are summarised', () => {
  const many = Array.from({ length: 60 }, (_, i) => `## Slice ${i + 1}: title ${i}\n**Wave:** ${i}\n`).join('\n')
  const a = buildMap(feature(many, { '30': 'green_pause' }), 'auto')
  expect(a.length).toBeLessThan(131072)
  expect(a).toContain('of 60')
  const tall = Array.from({ length: 300 }, (_, i) => `## Slice ${i + 1}: ${'long title '.repeat(20)}\n**Wave:** 0\n`).join('\n')
  const b = buildMap(feature(tall), 'night')
  expect(b.length).toBeLessThan(131072)
  expect(b).toContain('+292')
})

test('clip and wrap never cut a character in two', () => {
  expect(clip('a😀b😀c', 3)).toBe('a😀…')
  for (const line of wrap('😀'.repeat(60), 40, 12, 2)) expect(line).not.toMatch(/[\ud800-\udbff](?![\udc00-\udfff])/)
})

test('slugOf matches sdd_memory.project_slug for a repo path', () => {
  expect(slugOf('/Users/jay.nelson/Codebase/Claude-Plugins')).toBe('users-jay-nelson-codebase-claude-plugins')
  expect(slugOf('/x/Repo_A')).toBe('x-repo-a')
})

test('a prose mention of a field in a description does not override the real field', () => {
  const f = parseTasks('## Slice 1: x\nsee the **Wave:** field below\n**Wave:** 3\n')
  expect(f.slices[0]?.wave).toBe(3)
})
