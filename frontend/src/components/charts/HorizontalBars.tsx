import { useState } from 'react'
import {
  Bar,
  BarChart,
  LabelList,
  Rectangle,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { CHART_INK } from './palette'
import { ChartTooltip } from './ChartTooltip'

export interface BarRow {
  id: string
  name: string
  value: number | null
  /** Text at the end of the bar. */
  text: string
  fill: string
}

interface Props {
  rows: BarRow[]
  valueName: string
  formatValue: (value: number) => string
}

const ROW_HEIGHT = 34
// On phones, the usual names and labels would leave no room for the bars.
const NARROW = 360
const WIDE_LAYOUT = { names: 132, nameLength: 32, labels: 96 }
const NARROW_LAYOUT = { names: 84, nameLength: 22, labels: 80 }

function shorten(name: string, length: number) {
  return name.length > length ? `${name.slice(0, length - 1)}…` : name
}

export function HorizontalBars({ rows, valueName, formatValue }: Props) {
  const [narrow, setNarrow] = useState(false)
  const layout = narrow ? NARROW_LAYOUT : WIDE_LAYOUT
  // Without a value there is no bar, but its text is still shown.
  const bars = rows.map((row) => ({ ...row, length: row.value ?? 0 }))
  const names = new Map(rows.map(({ id, name }) => [id, name]))
  return (
    <ResponsiveContainer
      width="100%"
      height={rows.length * ROW_HEIGHT + 8}
      onResize={(width) => setNarrow(width < NARROW)}
    >
      <BarChart data={bars} layout="vertical" margin={{ top: 4, right: layout.labels, bottom: 4, left: 8 }}>
        <XAxis type="number" hide domain={[(min: number) => Math.min(min, 0), (max: number) => Math.max(max, 0)]} />
        {/* By id, because two partners can have the same name. */}
        <YAxis
          type="category"
          dataKey="id"
          width={layout.names}
          interval={0}
          tickLine={false}
          axisLine={false}
          tick={{ fontSize: 11, fill: CHART_INK.text }}
          tickFormatter={(id: string) => shorten(names.get(id) ?? id, layout.nameLength)}
        />
        <Tooltip
          cursor={{ fill: CHART_INK.grid, opacity: 0.5 }}
          content={({ active, payload, label }) => (
            <ChartTooltip
              active={active}
              label={names.get(String(label)) ?? String(label)}
              payload={rows
                .filter(({ id }) => payload?.length && id === label)
                .map(({ value, fill }) => ({ name: valueName, value, color: fill }))}
              format={formatValue}
            />
          )}
        />
        <Bar
          dataKey="length"
          barSize={18}
          radius={[0, 4, 4, 0]}
          isAnimationActive={false}
          // Without an own shape, Recharts drops empty bars together with their label.
          shape={(props) => <Rectangle {...props} />}
        >
          <LabelList
            dataKey="text"
            // Right of the zero line if the bar is negative, where it cannot meet the name.
            content={({ x, y, width, height, value }) => (
              <text
                x={Math.max(Number(x), Number(x) + Number(width)) + 5}
                y={Number(y) + Number(height) / 2}
                dominantBaseline="central"
                fontSize={11}
                fill="#36454f"
              >
                {value}
              </text>
            )}
          />
        </Bar>
        <ReferenceLine x={0} stroke={CHART_INK.axis} />
      </BarChart>
    </ResponsiveContainer>
  )
}
