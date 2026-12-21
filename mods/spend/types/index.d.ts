export type Unit = 'usd' | 'tokens'
export type Amount = {
  name: string
  tokens: number
  usd: number
  unpriced: boolean
}
export type Item = Amount & {
  id: string
  spark?: [tokens: number, usd: number][]
  subs?: Amount[]
  sub_count?: number
}
export type CardData = { count: number; rows: Item[] }
export type Day = { date: string; tokens: number; usd: number }
export type Payload = {
  report: {
    range: { days: number; first: string; last: string }
    totals: {
      tokens: number
      sessions: number
      calls: number
      usd: number
      unpriced: Record<string, number>
    }
    subagents: { tokens: number; usd: number }
    cold: { tokens: number; usd: number; share: number }
    tips: { title: string; tokens: number; usd: number }[]
    scan: { failed: string[] }
  }
  days: Day[]
  cards: Record<
    'type' | 'model' | 'project' | 'tool' | 'skill' | 'session' | 'pr',
    CardData
  >
}
export type View = {
  days: number
  unit: Unit
  /** The date every card is filtered to, or '' for the whole range. */
  picked: string
  /** Expanded rows as card:id, and cards showing all their rows. */
  open: string[]
  job: number
  /** How many days the scan under way covers; 0 when none is. */
  scanning: number
  error: string
  range: Payload | null
  day: Payload | null
}

declare module 'claude-code' {
  interface PluginState {
    spend: { view: Shaped<View> }
  }
}
