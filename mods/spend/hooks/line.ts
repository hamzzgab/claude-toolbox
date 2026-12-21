/** Dots of a braille cell, by row then column; each cell is 2 wide and 4 tall. */
const DOTS = [
  [0x01, 0x08],
  [0x02, 0x10],
  [0x04, 0x20],
  [0x40, 0x80],
]

export type Mark = { at: number; color: string }
export type Piece = { text: string; color?: string }

/** Where day `at` of `count` sits across the chart, 0 to 1: mid-column. */
const across = (at: number, count: number) => (at + 0.5) / count

/** The line as rows of text, each split where a marked day's dot changes color. */
export function textLine(
  values: number[],
  columns: number,
  rows: number,
  marks: Mark[],
): Piece[][] {
  const top = Math.max(...values, 1e-9)
  const wide = columns * 2
  const tall = rows * 4
  const cells = Array.from({ length: rows }, () =>
    Array.from({ length: columns }, () => 0),
  )
  const points = values.map((n, at) => ({
    x: Math.min(wide - 1, Math.floor(across(at, values.length) * wide)),
    y: Math.round((1 - n / top) * (tall - 1)),
  }))
  const plot = (x: number, y: number) => {
    const line = cells[y >> 2]
    if (line) line[x >> 1] = (line[x >> 1] ?? 0) | (DOTS[y & 3]?.[x & 1] ?? 0)
  }
  points.forEach((to, at) => {
    const from = points[at - 1] ?? to
    const steps = Math.max(Math.abs(to.x - from.x), Math.abs(to.y - from.y), 1)
    for (let n = 0; n <= steps; n++)
      plot(
        Math.round(from.x + ((to.x - from.x) * n) / steps),
        Math.round(from.y + ((to.y - from.y) * n) / steps),
      )
  })

  return cells.map((line, y) => {
    const pieces: Piece[] = []
    let text = ''
    line.forEach((dots, x) => {
      const mark = marks.findLast(one => {
        const point = points[one.at]

        return point && point.x >> 1 === x && point.y >> 2 === y
      })
      if (!mark) {
        text += dots ? String.fromCharCode(0x2800 + dots) : ' '

        return
      }
      if (text) pieces.push({ text })
      pieces.push({ text: '●', color: mark.color })
      text = ''
    })
    if (text) pieces.push({ text })

    return pieces
  })
}

/** The same line as an SVG document, filled softly down to zero. */
export function svgLine(
  values: number[],
  width: number,
  height: number,
  color: string,
  marks: Mark[],
) {
  const top = Math.max(...values, 1e-9)
  const pad = 8
  const points = values.map((n, at) => ({
    x: (across(at, values.length) * width).toFixed(1),
    y: (pad + (1 - n / top) * (height - 2 * pad)).toFixed(1),
  }))
  const path = points.map(({ x, y }) => `${x},${y}`).join(' ')
  const floor = height - pad
  const radius = values.length <= 31 ? 4 : 0
  const dots = points
    .map(({ x, y }, at) => {
      const mark = marks.findLast(one => one.at === at)
      const size = mark ? 6 : radius

      return size
        ? `<circle cx="${x}" cy="${y}" r="${size}" fill="${mark?.color ?? color}"/>`
        : ''
    })
    .join('')

  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">` +
    `<polygon points="${points[0]?.x},${floor} ${path} ${points.at(-1)?.x},${floor}" fill="${color}" fill-opacity="0.15"/>` +
    `<polyline points="${path}" fill="none" stroke="${color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>` +
    `${dots}</svg>`
  )
}

/** A sparkline: the line alone, with a dot on the last day. */
export function svgSpark(
  values: number[],
  width: number,
  height: number,
  color: string,
) {
  const top = Math.max(...values, 1e-9)
  const pad = 2.5
  const points = values.map((n, at) => {
    const x = pad + (at / Math.max(1, values.length - 1)) * (width - 2 * pad)

    return [x.toFixed(1), (pad + (1 - n / top) * (height - 2 * pad)).toFixed(1)]
  })
  const [x, y] = points.at(-1) ?? ['0', '0']

  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">` +
    `<polyline points="${points.map(one => one.join(',')).join(' ')}" fill="none" stroke="${color}" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"/>` +
    `<circle cx="${x}" cy="${y}" r="2" fill="${color}"/></svg>`
  )
}
