export type SliceStatus = 'done' | 'active' | 'pending'

export type SliceView = {
  id: string
  title: string
  description: string
  wave: number
  risk: string
  dependsOn: string
  kind: string
  phase: string
  status: SliceStatus
}

export type FeatureView = {
  slug: string
  title: string
  phase: string
  slices: SliceView[]
  /** Slice ids being worked on now (a wave can run several), else the next pending one. */
  currentIds: string[]
  previousId: string | null
  nextId: string | null
  updatedAt: number
}

export type SliceMapView = {
  feature: FeatureView | null
  featureCount: number
  note: string
}

declare module 'claude-code' {
  interface PluginState {
    'agent-isdd': { sliceMapView: Shaped<SliceMapView>; sliceMapPick: Shaped<string> }
  }
}
