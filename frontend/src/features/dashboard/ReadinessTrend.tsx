import { ChartNoAxesColumn, ChevronDown } from 'lucide-react'
import { useState } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { DashboardMetrics } from '../../api/assessments'
import { chartGrid, chartInk, chartPrimary, chartTooltip } from '../../components/ui/chart-theme'
import { EmptyState } from '../../components/ui/primitives'

const dateFormat = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', timeZone: 'UTC' })
const millisecondsPerDay = 86_400_000

export default function AssessmentTrend({ history }: { history: DashboardMetrics['daily_scores'] | null }) {
  const [weeks, setWeeks] = useState(4)
  const end = new Date().setUTCHours(0, 0, 0, 0)
  const start = end - (weeks * 7 - 1) * millisecondsPerDay
  const trend = (history ?? []).map((point) => ({ time: Date.parse(point.day), score: point.score }))
    .filter(({ time }) => time >= start && time <= end).sort((a, b) => a.time - b.time)

  return <section className="panel trend-panel" aria-labelledby="trend-heading">
    <header className="panel-header trend-header">
      <div><h2 id="trend-heading">Assessment performance</h2><p>Average assessment score by completion date (UTC).</p></div>
      <label className="range-control">
        <span className="visually-hidden">Assessment performance time range</span>
        <select value={weeks} onChange={(event) => setWeeks(Number(event.currentTarget.value))}>
          <option value={4}>Last 4 weeks</option><option value={8}>Last 8 weeks</option><option value={12}>Last 12 weeks</option>
        </select>
        <ChevronDown size={15} aria-hidden="true" />
      </label>
    </header>

    {trend.length > 0 ? <>
      <div className="chart-frame">
        <ResponsiveContainer width="100%" height="100%" debounce={60}>
          <AreaChart data={trend} margin={{ top: 13, right: 12, bottom: 0, left: 0 }} title="Average assessment score by completion date">
            <defs><linearGradient id="assessment-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={chartPrimary} stopOpacity=".28" /><stop offset="100%" stopColor={chartPrimary} stopOpacity=".03" /></linearGradient></defs>
            <CartesianGrid stroke={chartGrid} strokeDasharray="4 5" vertical={false} />
            <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} width={43} tick={chartInk} axisLine={false} unit="%" />
            <XAxis type="number" scale="time" dataKey="time" domain={[start, end + millisecondsPerDay / 3]} tick={chartInk} tickLine={false} tickMargin={10} minTickGap={28} tickFormatter={(value) => dateFormat.format(value)} />
            <Tooltip {...chartTooltip} formatter={(value) => [`${value}%`, 'Average score']} labelFormatter={(value) => dateFormat.format(Number(value))} />
            <Area dataKey="score" type="linear" stroke={chartPrimary} strokeWidth={2} fill="url(#assessment-area)" dot={{ r: 3, fill: chartPrimary }} isAnimationActive={false} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <details className="intelligence-details"><summary>Assessment chart data</summary>
        <dl className="chart-data-list">{trend.map((row) => <div key={row.time}><dt>{dateFormat.format(row.time)}</dt><dd>{row.score}%</dd></div>)}</dl>
      </details>
    </> : <div className="chart-blank" role="status"><EmptyState icon={ChartNoAxesColumn}
      title={history ? 'No completed assessments in this period' : 'Assessment scores unavailable'}
      detail={history ? `No assessment scores in the last ${weeks} weeks.` : 'Scores appear when assessment activity loads.'} /></div>}
  </section>
}
