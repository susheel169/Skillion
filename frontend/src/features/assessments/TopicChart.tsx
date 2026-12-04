import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { chartCursor, chartGrid, chartInk, chartPrimary, chartTooltip } from '../../components/ui/chart-theme'
import type { Result } from '../../api/assessments'

export default function TopicChart({ topics }: { topics: Result['result']['topics'] }) {
  return (
    <div className="topic-chart" style={{ height: Math.max(112, topics.length * 34 + 34) }}>
      <ResponsiveContainer width="100%" height="100%" debounce={60}>
        <BarChart data={topics} layout="vertical" margin={{ top: 12, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid horizontal={false} stroke={chartGrid} strokeDasharray="4 5" />
          <XAxis type="number" domain={[0, 100]} unit="%" tick={chartInk} />
          <YAxis
            type="category" dataKey="label" width={115} tick={chartInk}
            tickFormatter={(value: string) => value.length > 18 ? `${value.slice(0, 16)}…` : value}
          />
          <Tooltip {...chartTooltip} cursor={chartCursor} formatter={(value) => [`${value}%`, 'Score']} />
          <Bar dataKey="score" fill={chartPrimary} radius={[0, 6, 6, 0]} barSize={13} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
