import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { chartCursor, chartGrid, chartInk, chartPrimary, chartTooltip } from '../../components/ui/chart-theme'
import type { Metric } from '../../api/institution'

export default function InstitutionChart({ rows }: { rows: Metric[] }) {
  const data = rows.map((row, index) => ({ number: index + 1, label: `${row.group} · ${row.metric}`, result: row.value }))
  return <figure className="institution-chart">
    <figcaption>Published percentages</figcaption>
    <div style={{ height: 46 + data.length * 31 }}>
      <ResponsiveContainer width="100%" height="100%" debounce={60}>
        <BarChart data={data} layout="vertical" margin={{ left: 0, right: 15 }}>
          <CartesianGrid stroke={chartGrid} horizontal={false} />
          <XAxis type="number" domain={[0, 100]} unit="%" tick={chartInk} />
          <YAxis type="category" width={29} dataKey="number" tick={chartInk} />
          <Tooltip {...chartTooltip} cursor={chartCursor} labelFormatter={(value) => data[Number(value) - 1]?.label ?? ''} formatter={(value) => [`${value}%`, 'Percentage']} />
          <Bar dataKey="result" fill={chartPrimary} radius={[0, 4, 4, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
    <ol className="institution-chart-labels">{data.map((row) => <li key={row.number}>{row.label}</li>)}</ol>
  </figure>
}
