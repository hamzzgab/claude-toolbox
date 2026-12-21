import { expect, test } from 'claude-code/testing'

const PANE = {
  plugin: 'spend',
  component: 'Pane',
  requestId: 'spend',
  props: {
    title: 'Spend',
    isFocused: false,
    bodyColumns: 80,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const

const typed = (args: string) =>
  ({
    command: 'spend',
    args,
    origin: { kind: 'composer' },
    presentation: { isFullscreen: true, columns: 120 },
  }) as const

/** A payload whose rows add up: every card holds the same tokens and dollars. */
const payload = (days: { date: string; tokens: number; usd: number }[]) => {
  const tokens = days.reduce((n, day) => n + day.tokens, 0)
  const usd = days.reduce((n, day) => n + day.usd, 0)
  const part = (name: string, share: number, more = {}) => ({
    id: name,
    name,
    tokens: tokens * share,
    usd: usd * share,
    unpriced: false,
    ...(days.length > 1 && {
      spark: days.map(day => [day.tokens * share, day.usd * share]),
    }),
    ...more,
  })
  const whole = (rows: unknown[]) => ({ count: rows.length, rows })

  return {
    report: {
      range: { days: days.length, first: days[0]?.date, last: days.at(-1)?.date },
      totals: { tokens, usd, sessions: 2, calls: 4, unpriced: {} },
      subagents: { tokens: tokens / 10, usd: usd / 10 },
      cold: { tokens: tokens / 20, usd: usd / 20, share: 0.44 },
      tips: [{ title: 'Compact earlier', tokens: tokens / 2, usd: usd / 2 }],
      scan: { failed: [] },
    },
    days,
    cards: {
      type: whole([part('Cache read', 0.9), part('Output', 0.1)]),
      model: whole([part('claude-opus-5-5', 1)]),
      project: whole([
        part('website', 1, {
          subs: [part('First chat', 0.75), part('Second chat', 0.25)],
          sub_count: 2,
        }),
      ]),
      tool: whole([part('Bash', 1)]),
      pr: whole([part('#23 · 2 agents · 2026-12-14 · opus-5-5', 0.1)]),
      skill: whole(Array.from({ length: 8 }, (_, n) => part(`skill-${n}`, 0.125))),
      session: whole([]),
    },
  }
}
const RANGE = payload([
  { date: '2026-12-13', tokens: 3_000_000, usd: 30 },
  { date: '2026-12-14', tokens: 1_000_000, usd: 12.34 },
])
const DAY = payload([{ date: '2026-12-14', tokens: 1_000_000, usd: 12.34 }])

for (const surface of ['terminal', 'desktop', 'vscode', 'mobile'] as const)
  test(`cards, toggle, day filter and expanding on ${surface}`, async ($, on) => {
    const runs: string[] = []
    let isBroken = false
    let finish = () => {}
    on('command.register', () => ({ value: { command: 'spend' } }))
    on('ui.open', () => ({ value: { isPlaced: true } }))
    on('session.start', (_, e) => ({ cwd: e.cwd }))
    on('process.hookEnv', () => ({ value: { CLAUDE_PLUGIN_DATA: '/data' } }))
    on('process.run', async (_, e) => {
      const argv = e.argv.join(' ')
      runs.push(argv)
      await new Promise<void>(resolve => (finish = resolve))

      return {
        value: {
          exitCode: isBroken ? 1 : 0,
          stdout: isBroken ? '' : JSON.stringify(argv.includes('--end') ? DAY : RANGE),
          stderr: isBroken ? 'Traceback\nValueError: bad' : '',
          isStdoutTruncated: false,
          isStderrTruncated: false,
        },
      }
    })
    const drain = async () => {
      for (let n = 0; n < 500; n++) await Promise.resolve()
    }
    const land = async () => {
      await drain()
      finish()
      await drain()
    }

    await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
    await $.command.run(typed('7d'))
    const ui = await $.ui.mount({ ...PANE, surface })
    const has = async (text: RegExp) =>
      (await ui.find({ type: 'Text', text })) !== undefined

    expect(await has(/Scanning 7 days of transcripts/)).toBe(true)
    await land()
    expect(await has(/Scanning/)).toBe(false)

    // Tokens first, then dollars, for the same rows.
    expect(await has(/^4\.0M$/)).toBe(true)
    expect(await has(/^3\.6M$/)).toBe(true)
    await ui.press({ key: 'unit-usd' })
    expect(await has(/^\$42\.34$/)).toBe(true)
    expect(await has(/^\$38\.11$/)).toBe(true)
    expect(await has(/^4\.0M$/)).toBe(false)
    expect(await has(/^~\$21\.17$/)).toBe(true)

    // A card with no rows is hidden.
    expect(await has(/^Tool$/)).toBe(true)
    expect(await has(/Top sessions/)).toBe(false)
    expect(await has(/#23 · 2 agents/)).toBe(true)

    // Expanding a row, and showing every skill.
    expect(await has(/First chat/)).toBe(false)
    await ui.press({ key: 'open project:website' })
    expect(await has(/First chat/)).toBe(true)
    expect(await has(/other \(2\)/)).toBe(true)
    await ui.press({ key: 'all:skill' })
    expect(await has(/skill-7/)).toBe(true)
    expect(await has(/other \(2\)/)).toBe(false)

    // Pressing a date filters; pressing it again brings the range back at once.
    await ui.press({ key: 'day 2026-12-14' })
    await land()
    expect(runs.at(-1)).toContain('--days 1 --end 2026-12-14')
    expect(await has(/press the date again to clear/)).toBe(true)
    expect(await has(/#23 · 2 agents/)).toBe(false)
    expect(await has(/^\$12\.34$/)).toBe(true)
    expect(await has(/^\$42\.34$/)).toBe(false)
    const before = runs.length
    await ui.press({ key: 'day 2026-12-14' })
    await drain()
    expect(runs.length).toBe(before)
    expect(await has(/^\$42\.34$/)).toBe(true)
    expect(await has(/press the date again/)).toBe(false)

    // A reload runs session.start again and keeps the view.
    await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
    expect(await has(/First chat/)).toBe(true)
    expect(await has(/^\$42\.34$/)).toBe(true)

    // A failed scan says so and keeps the last good numbers.
    isBroken = true
    await ui.press({ key: 'rescan' })
    await land()
    expect(runs.at(-1)).toContain('--rescan')
    expect(await has(/ValueError: bad/)).toBe(true)
    expect(await has(/^\$42\.34$/)).toBe(true)
    await ui.unmount()
  })

test('a narrow pane still draws, and a bad range is refused', async ($, on) => {
  on('command.register', () => ({ value: { command: 'spend' } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })
  for (const args of ['soon', '0', '366'])
    expect((await $.command.run(typed(args))).text).toContain('1 to 365')
  const ui = await $.ui.mount({
    ...PANE,
    props: { ...PANE.props, bodyColumns: 30 },
    surface: 'terminal',
  })
  expect(await ui.find({ key: 'range-7' })).toBeDefined()
  await ui.unmount()
})
