import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import { svgLine, svgSpark, textLine } from './line'
import type { Amount, CardData, Day, Payload, Unit, View } from '../types'

const PANE = 'spend'
const RANGES = [1, 7, 14, 30]
const MAX_DAYS = 365
const INK = '#E6EDF3'
const SOFT = '#9DA7B3'
const EDGE = '#30363D'
const PAPER = '#0D1117'
const BLUE = '#58A6FF'
const PEAK = '#F0883E'
const RED = '#F85149'
const TYPE_COLORS: Record<string, string> = {
  'Cache read': BLUE,
  'Cache write': PEAK,
  Output: '#3FB950',
  'Fresh input': '#8B949E',
}
const VALUE = 9
const BAR = 12
const SPARK = 14

const START: View = {
  days: 7,
  unit: 'tokens',
  picked: '',
  open: [],
  job: 0,
  scanning: 0,
  error: '',
  range: null,
  day: null,
}
// Change the tag when View or Payload changes: stored values outlive a reload.
const view = atom({ plugin: 'spend', key: 'view' } as const, START, {
  shape: 'view-3',
})

const size = (n: number) =>
  n >= 999_950_000
    ? `${(n / 1e9).toFixed(2)}B`
    : n >= 999_500
      ? `${(n / 1e6).toFixed(1)}M`
      : n >= 1000
        ? `${Math.round(n / 1000)}k`
        : String(Math.round(n))
const money = (usd: number) =>
  usd > 0 && usd < 0.005 ? '<$0.01' : `$${usd.toFixed(2)}`
const rangeName = (days: number) => (days === 1 ? 'Today' : `${days}d`)
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** "today", "14" or "14d" as a number of days; undefined when out of range. */
const parseDays = (text: string) => {
  const word = text.trim().toLowerCase()
  if (word === 'today') return 1
  const days = Number(/^(\d{1,3})\s*d?$/.exec(word)?.[1])

  return days >= 1 && days <= MAX_DAYS ? days : undefined
}

/** Scans in a child process, so the pane stays live. The newest scan wins. */
async function scan(
  $: EngineInterface,
  ask: { days: number; isRescan?: boolean; date?: string },
) {
  const { days, isRescan, date } = ask
  let job = 0
  await update($, view, old => {
    job = old.job + 1

    return date
      ? { ...old, job, picked: date, day: null, scanning: 1, error: '' }
      : { ...old, job, days, picked: '', day: null, scanning: days, error: '' }
  })
  let found: Payload | null = null
  let error = ''
  try {
    const env = await $.process.hookEnv()
    const argv = ['python3', '-I', `${$.plugin.root}/resources/view_data.py`]
    argv.push('--days', String(date ? 1 : days))
    if (date) argv.push('--end', date)
    if (env.CLAUDE_PLUGIN_DATA) argv.push('--cache', env.CLAUDE_PLUGIN_DATA)
    if (isRescan) argv.push('--rescan')
    const ran = await $.process.run(argv, { timeoutMs: 300_000 })
    if (ran.exitCode === 0) found = JSON.parse(ran.stdout) as Payload
    else error = ran.stderr.trim().split('\n').pop() || 'the scan failed'
  } catch (cause) {
    error = cause instanceof Error ? cause.message : String(cause)
  }
  await update($, view, old => {
    if (old.job !== job) return old
    const done = { ...old, scanning: 0, error }
    if (date) return found ? { ...done, day: found } : { ...done, picked: '' }

    return { ...done, range: found ?? old.range }
  })
}

/** Filters to a date, or back to the whole range when it is already picked. */
async function pick($: EngineInterface, date: string) {
  const { picked, days } = await read($, view)
  if (picked !== date) return scan($, { days, date })
  await update($, view, old => ({
    ...old,
    job: old.job + 1,
    scanning: 0,
    picked: '',
    day: null,
  }))
}

const toggle = ($: EngineInterface, key: string) =>
  update($, view, old => ({
    ...old,
    open: old.open.includes(key)
      ? old.open.filter(one => one !== key)
      : [...old.open, key],
  }))

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'spend',
      description: 'Show where your Claude Code tokens go',
      argumentHint: '[today | days]',
    })
    // A reload kills a scan under way; do not leave the pane saying it runs.
    await update($, view, old => ({
      ...old,
      scanning: 0,
      picked: old.day ? old.picked : '',
    }))

    return next(e)
  })

  on('command.run', { command: 'spend' }, async ($, e) => {
    const asked = e.args.trim()
    const days = asked ? parseDays(asked) : (await read($, view)).days
    if (!days)
      return { text: 'Use /spend, /spend today or /spend 14 (1 to 365 days).' }
    const { isPlaced } = await $.ui.open({
      id: PANE,
      title: 'Spend',
      backgroundColor: PAPER,
    })
    void scan($, { days })

    return {
      text: isPlaced
        ? `Spend pane opened (${rangeName(days)}).`
        : 'This window cannot show panes. Run /spend in the desktop app or a fullscreen terminal.',
    }
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Text, Button, Input } = $.ui.resolve(e)
    const Svg = e.surface === 'terminal' ? null : $.ui.resolve(e).Svg
    const state = await read($, view)
    const { unit, picked, open, range } = state
    const data = picked ? state.day : range
    const columns = Math.max(34, Math.min(e.props.bodyColumns, 110))
    const inner = columns - 4
    const isRoomy = inner >= 58

    const amount = (one: { tokens: number; usd: number }) =>
      unit === 'usd' ? one.usd : one.tokens
    const print = (n: number) => (unit === 'usd' ? money(n) : size(n))
    const value = (one: Amount) =>
      unit === 'usd' && one.unpriced && one.usd === 0
        ? 'unpriced'
        : print(amount(one))

    const card = (title: string, note: string, body: JSX.Element) => (
      <Box
        flexDirection="column"
        width={columns}
        borderStyle="round"
        borderColor={EDGE}
        paddingX={1}
      >
        <Box flexDirection="row" gap={1}>
          <Box flexShrink={0}>
            <Text bold color={INK}>
              {title}
            </Text>
          </Box>
          <Box flexShrink={1} minWidth={0}>
            <Text dimColor color={SOFT} wrap="truncate-end">
              {note}
            </Text>
          </Box>
        </Box>
        {body}
      </Box>
    )

    const spark = (
      values: number[],
      color: string,
      alt: string,
      box: { cells: number; width: number; height: number },
    ) =>
      Svg ? (
        <Svg
          source={svgSpark(values, box.width, box.height, color)}
          alt={alt}
          width={box.width}
          height={box.height}
        />
      ) : (
        <Text color={color}>
          {textLine(values, box.cells, 1, [])[0]?.map(one => one.text).join('')}
        </Text>
      )

    /** Every bar list row: value, bar, label, sparkline. Only the label shrinks. */
    const row = (one: {
      value: string
      share: number
      color: string
      label: string
      spark?: number[]
      toggle?: { key: string; isOpen: boolean }
      isSub?: boolean
      hasToggles?: boolean
    }) => {
      const share = Math.min(1, Math.max(0, one.share))
      const width =
        e.surface === 'terminal'
          ? Math.max(1, Math.round(share * BAR))
          : `${Math.max(2, Math.round(share * 100))}%`
      const expand = one.toggle

      return (
        <Box flexDirection="row" width={inner} gap={1}>
          <Box width={VALUE} flexShrink={0} justifyContent="flex-end">
            <Text tabular color={one.isSub ? SOFT : INK}>
              {one.value}
            </Text>
          </Box>
          <Box width={BAR} flexShrink={0} alignItems="center">
            {share > 0 && (
              <Box width={width} height={1} backgroundColor={one.color} />
            )}
          </Box>
          {one.hasToggles && (
            <Box width={2} flexShrink={0}>
              {expand && (
                <Button
                  key={`open ${expand.key}`}
                  plain
                  label={expand.isOpen ? '▾' : '▸'}
                  onPress={() => toggle($, expand.key)}
                >
                  <Text color={SOFT}>{expand.isOpen ? '▾' : '▸'}</Text>
                </Button>
              )}
            </Box>
          )}
          <Box flexGrow={1} flexShrink={1} minWidth={0}>
            <Text color={one.isSub ? SOFT : INK} wrap="truncate-end">
              {one.isSub ? `  ${one.label}` : one.label}
            </Text>
          </Box>
          {one.spark && isRoomy && (
            <Box width={SPARK} flexShrink={0}>
              {spark(one.spark, one.color, `${one.label} per day`, {
                cells: SPARK,
                width: 98,
                height: 16,
              })}
            </Box>
          )}
        </Box>
      )
    }

    const barList = (list: {
      id: string
      title: string
      note: string
      card: CardData
      total: number
      limit: number
      color: string | ((name: string) => string)
      hasShowAll?: boolean
    }) => {
      const paint = (name: string) =>
        typeof list.color === 'string' ? list.color : list.color(name)
      const ranked = [...list.card.rows].sort((a, b) => amount(b) - amount(a))
      if (ranked.length === 0) return null
      const allKey = `all:${list.id}`
      const isAll = list.hasShowAll === true && open.includes(allKey)
      const shown = isAll ? ranked : ranked.slice(0, list.limit)
      const hidden = list.card.count - shown.length
      const rest = Math.max(
        0,
        list.total - shown.reduce((sum, one) => sum + amount(one), 0),
      )
      const top = Math.max(...shown.map(amount), hidden > 0 ? rest : 0) || 1
      const hasToggles = ranked.some(one => one.subs)
      const rows: JSX.Element[] = []
      for (const one of shown) {
        const key = `${list.id}:${one.id}`
        const isOpen = open.includes(key)
        rows.push(
          row({
            value: value(one),
            share: amount(one) / top,
            color: paint(one.name),
            label: one.name,
            spark: picked ? undefined : one.spark?.map(([t, u]) => (unit === 'usd' ? u : t)),
            toggle: one.subs && { key, isOpen },
            hasToggles,
          }),
        )
        if (!one.subs || !isOpen) continue
        const subs = [...one.subs]
          .sort((a, b) => amount(b) - amount(a))
          .slice(0, 5)
        for (const sub of subs)
          rows.push(
            row({
              value: value(sub),
              share: amount(sub) / top,
              color: paint(one.name),
              label: sub.name,
              isSub: true,
              hasToggles,
            }),
          )
        const more = (one.sub_count ?? subs.length) - subs.length
        const left = Math.max(
          0,
          amount(one) - subs.reduce((sum, sub) => sum + amount(sub), 0),
        )
        if (more > 0)
          rows.push(
            row({
              value: print(left),
              share: left / top,
              color: paint(one.name),
              label: `other (${more})`,
              isSub: true,
              hasToggles,
            }),
          )
      }
      if (hidden > 0)
        rows.push(
          row({
            value: print(rest),
            share: rest / top,
            color: '#8B949E',
            label: `other (${hidden})`,
            hasToggles,
          }),
        )

      return card(
        list.title,
        list.note,
        <Box flexDirection="column">
          {rows}
          {list.hasShowAll && ranked.length > list.limit && (
            <Button
              key={allKey}
              onPress={() => toggle($, allKey)}
            >
              {isAll ? 'Show less' : `Show all ${ranked.length}`}
            </Button>
          )}
        </Box>,
      )
    }

    const filterBar = (
      <Box flexDirection="column" width={columns}>
        <Box flexDirection="row" flexWrap="wrap" columnGap={1} alignItems="center">
          <Text color={SOFT}>Last</Text>
          {RANGES.map(n => (
            <Button
              key={`range-${n}`}
              variant={n === state.days ? 'primary' : 'secondary'}
              onPress={() => void scan($, { days: n })}
            >
              {rangeName(n)}
            </Button>
          ))}
          <Box width={12} flexShrink={0}>
            <Input
              key="custom"
              placeholder="1-365 days"
              value={RANGES.includes(state.days) ? '' : String(state.days)}
              submitLabel="show"
              onSubmit={text => {
                const asked = parseDays(text)
                if (asked) void scan($, { days: asked })
                else $.ui.toast('Type a number of days from 1 to 365.')
              }}
            />
          </Box>
          <Text color={SOFT}>·</Text>
          {(['usd', 'tokens'] as Unit[]).map(one => (
            <Button
              key={`unit-${one}`}
              variant={one === unit ? 'primary' : 'secondary'}
              onPress={() => update($, view, old => ({ ...old, unit: one }))}
            >
              {one === 'usd' ? '$' : 'Tokens'}
            </Button>
          ))}
          <Button
            key="rescan"
            onPress={() => void scan($, { days: state.days, isRescan: true })}
          >
            ↻
          </Button>
        </Box>
        {state.scanning > 0 && (
          <Text color={SOFT}>
            Scanning {plural(state.scanning, 'day')} of transcripts...
          </Text>
        )}
        {state.error !== '' && (
          <Text color={RED}>Scan failed: {state.error}</Text>
        )}
      </Box>
    )

    const totalCard = ({ report, days }: Payload) => {
      const { totals, subagents, cold } = report
      const unpriced = Object.keys(totals.unpriced)

      return card(
        'Total',
        picked
          ? `${picked}, press the date again to clear`
          : unit === 'usd'
            ? 'list price estimate, not billed on your plan'
            : 'tokens',
        <Box flexDirection="column">
          <Box flexDirection="row" gap={2} alignItems="center">
            <Text bold size="title" color={INK}>
              {print(amount(totals))}
            </Text>
            {!picked &&
              days.length > 1 &&
              spark(days.map(amount), BLUE, 'Use per day', {
                cells: 28,
                width: 168,
                height: 28,
              })}
          </Box>
          <Text dimColor color={SOFT}>
            {plural(totals.sessions, 'session')} · {plural(totals.calls, 'call')}
            {' · subagents '}
            {print(amount(subagents))} · cold rewrites {print(amount(cold))} (
            {Math.round(cold.share * 100)}% of write)
          </Text>
          {unpriced.length > 0 && (
            <Text color={PEAK}>Unpriced, so not in $: {unpriced.join(', ')}</Text>
          )}
          {report.scan.failed.map(problem => (
            <Text color={RED}>Problem: {problem}</Text>
          ))}
        </Box>,
      )
    }

    const trendCard = (days: Day[]) => {
      const values = days.map(amount)
      const top = Math.max(...values)
      if (top <= 0) return null
      const peak = values.indexOf(top)
      const chosen = days.findIndex(day => day.date === picked)
      const marks = [{ at: peak, color: PEAK }]
      if (chosen >= 0) marks.push({ at: chosen, color: INK })
      // Equal columns keep each date under its point: "12-02" while that fits,
      // then "2". A long range has no room for that, so its dates are a list.
      const room = inner / days.length
      const isFull = room >= 7
      const isOneRow = room >= (Svg ? 2.2 : 3)
      const tall = 7
      const first = days[0]?.date.slice(5)
      const last = days.at(-1)?.date.slice(5)

      return card(
        'Trend',
        `${isFull ? '' : `${first} to ${last} · `}busiest ${days[peak]?.date.slice(5)}, ${print(top)}`,
        <Box flexDirection="column">
          {/* A set height, so the page cannot jump while the image is redrawn. */}
          <Box flexDirection="column" width={inner} height={tall}>
            {Svg ? (
              <Svg
                source={svgLine(values, inner * 10, tall * 20, BLUE, marks)}
                alt={`Use per day, busiest ${days[peak]?.date} with ${print(top)}`}
              />
            ) : (
              textLine(values, inner, tall, marks).map(pieces => (
                <Box flexDirection="row" height={1}>
                  {pieces.map(piece => (
                    <Text color={piece.color ?? BLUE}>{piece.text}</Text>
                  ))}
                </Box>
              ))
            )}
          </Box>
          {!isOneRow && (
            <Box
              flexDirection="row"
              width={inner}
              justifyContent="space-between"
            >
              <Text color={SOFT}>{first}</Text>
              <Text color={SOFT}>{last}</Text>
            </Box>
          )}
          {!isOneRow && (
            <Box marginTop={1}>
              <Text dimColor color={SOFT}>
                Pick a day
              </Text>
            </Box>
          )}
          <Box
            flexDirection="row"
            width={inner}
            flexWrap={isOneRow ? 'nowrap' : 'wrap'}
          >
            {days.map(day => {
              const label =
                isFull || !isOneRow
                  ? day.date.slice(5)
                  : String(Number(day.date.slice(8)))
              const isPicked = day.date === picked

              return (
                <Box
                  width={isOneRow ? 1 : 7}
                  flexGrow={isOneRow ? 1 : 0}
                  flexShrink={0}
                  justifyContent={isOneRow ? 'center' : 'flex-start'}
                >
                  <Button
                    key={`day ${day.date}`}
                    plain
                    label={label}
                    onPress={() => void pick($, day.date)}
                  >
                    <Text
                      bold={isPicked}
                      underline={isPicked}
                      color={isPicked ? INK : SOFT}
                    >
                      {label}
                    </Text>
                  </Button>
                </Box>
              )
            })}
          </Box>
        </Box>,
      )
    }

    const savingsCard = (report: Payload['report']) => {
      const tips = report.tips
        .filter(tip => amount(tip) > 0)
        .sort((a, b) => amount(b) - amount(a))
        .slice(0, 5)
      const top = tips[0] ? amount(tips[0]) : 1
      if (tips.length === 0) return null

      return card(
        'Savings',
        'rough, overlapping',
        <Box flexDirection="column">
          {tips.map(tip =>
            row({
              value: `~${print(amount(tip))}`,
              share: amount(tip) / top,
              color: '#3FB950',
              label: tip.title,
            }),
          )}
        </Box>,
      )
    }

    const lists = ({ report, cards }: Payload) => {
      const total = amount(report.totals)

      return [
        barList({ id: 'type', title: 'Token type', note: 'cache read is the context, re-read on every call', card: cards.type, total, limit: 4, color: name => TYPE_COLORS[name] ?? BLUE }),
        savingsCard(report),
        barList({ id: 'model', title: 'Model', note: plural(cards.model.count, 'model'), card: cards.model, total, limit: 5, color: BLUE }),
        barList({ id: 'project', title: 'Repo', note: plural(cards.project.count, 'repo'), card: cards.project, total, limit: 5, color: '#A371F7' }),
        barList({ id: 'tool', title: 'Tool', note: "estimate, a call's tokens are split across its tools", card: cards.tool, total, limit: 6, color: '#D29922' }),
        barList({ id: 'skill', title: 'Skills', note: 'estimate, calls while a skill is in force', card: cards.skill, total, limit: 6, color: '#2EA043', hasShowAll: true }),
        !picked &&
          barList({ id: 'pr', title: 'PR reviews', note: 'subagents asked to review a PR', card: cards.pr, total: cards.pr.rows.reduce((sum, one) => sum + amount(one), 0), limit: 5, color: '#DB61A2', hasShowAll: true }),
        barList({ id: 'session', title: 'Top sessions', note: plural(cards.session.count, 'session'), card: cards.session, total, limit: 4, color: RED }),
        <Text dimColor color={SOFT}>
            Real use is somewhat higher: some background calls are not in the
            transcripts.
          </Text>,
      ].filter(one => Boolean(one))
    }

    return (
      <Box flexDirection="column" width={columns} gap="sm">
        {filterBar}
        {data && totalCard(data)}
        {range && trendCard(range.days)}
        {data && data.report.totals.calls > 0 && lists(data)}
      </Box>
    )
  })
}
