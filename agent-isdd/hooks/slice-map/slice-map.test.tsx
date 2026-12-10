import { expect, test } from 'claude-code/testing'

import { buildFeature } from './parse'
import { buildMap, wrap } from './svg'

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

test('the desktop pane draws the map as one Svg', async ($, on) => {
  seed(on)
  const ui = await $.ui.mount({ ...PANE, surface: 'desktop' })
  const svg = await ui.find({ type: 'Svg' })
  expect(svg).toBeTruthy()
  await ui.unmount()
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

test('no tag in the SVG repeats an attribute (it would not parse)', () => {
  const f = build({ '1': 'refactor_complete', '2': 'green_pause' })
  for (const mode of ['auto', 'day', 'night'] as const) {
    for (const tag of buildMap(f, mode).match(/<[a-zA-Z][^>]*>/g) ?? []) {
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
