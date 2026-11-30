import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CHART_INK } from './palette'
import { ChartTooltip } from './ChartTooltip'

export interface Series {
  key: string
  name: string
  color: string
  /** Drawn below the axis. Rows and tooltip keep the amount as received. */
  below?: boolean
}

interface Props {
  rows: ({ label: string } & Record<string, string | number | null>)[]
  series: Series[]
  formatAxis: (value: number) => string
  formatValue: (value: number) => string
}

export function StackedColumns({ rows, series, formatAxis, formatValue }: Props) {
  const below = new Set(series.filter((item) => item.below).map(({ key }) => key))
  // 0 - value, because -value would turn 0 into -0.
  const negate = (value: unknown) => (typeof value === 'number' ? 0 - value : value)
  const bars = rows.map((row) =>
    Object.fromEntries(
      Object.entries(row).map(([key, value]) => [key, below.has(key) ? negate(value) : value]),
    ),
  )
  const tick = { fontSize: 11, fill: CHART_INK.text }
  return (
    <>
      <ul className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {series.map(({ key, name, color }) => (
          <li key={key} className="flex items-center gap-1.5">
            <span className="size-2.5 rounded-xs" style={{ background: color }} />
            {name}
          </li>
        ))}
      </ul>
      <ResponsiveContainer width="100%" height={230}>
        {/* Negative values are stacked below the axis. */}
        <BarChart data={bars} stackOffset="sign" margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke={CHART_INK.grid} />
          <XAxis
            dataKey="label"
            tick={tick}
            tickLine={false}
            axisLine={{ stroke: CHART_INK.axis }}
          />
          <YAxis width={64} tick={tick} tickLine={false} axisLine={false} tickFormatter={formatAxis} />
          <Tooltip
            cursor={{ fill: CHART_INK.grid, opacity: 0.5 }}
            content={({ active, payload, label }) => (
              <ChartTooltip
                active={active}
                label={label}
                payload={payload?.map(({ name, value, color, dataKey }) => ({
                  name: String(name),
                  value: below.has(String(dataKey)) ? negate(value) : value,
                  color,
                }))}
                format={formatValue}
              />
            )}
          />
          {series.map(({ key, name, color }) => (
            <Bar
              key={key}
              dataKey={key}
              name={name}
              fill={color}
              stackId="total"
              maxBarSize={24}
              stroke="#ffffff"
              strokeWidth={1}
              isAnimationActive={false}
            />
          ))}
          <ReferenceLine y={0} stroke={CHART_INK.text} />
        </BarChart>
      </ResponsiveContainer>
    </>
  )
}
