import { useCallback, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { chartGrid, chartInk, chartPrimary, chartSecondary, chartTooltip } from '../../components/ui/chart-theme'
import { intelligenceApi } from '../../api/intelligence'
import type { Weeks } from '../../api/intelligence'
import { AssessmentLoad, useAssessmentLoad } from '../assessments/shared'
import type { SessionAware } from '../assessments/shared'
import { pct, quantity } from './shared'

const dateFormatter = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short' })

export default function HistoryChart({ role, onSessionExpired }: SessionAware & { role: string }) {
  const [weeks, setWeeks] = useState<Weeks>(4)
  return (
    <section className="panel trend-panel" aria-labelledby="readiness-trend-heading">
      <header className="panel-header trend-header">
        <div><h2 id="readiness-trend-heading">Readiness history</h2><p>Recorded snapshots for one role and policy version.</p></div>
        <label className="range-control">
          <span className="visually-hidden">Readiness history time range</span>
          <select value={weeks} onChange={(event) => setWeeks(Number(event.currentTarget.value) as Weeks)}>
            <option value={4}>Last 4 weeks</option><option value={8}>Last 8 weeks</option><option value={12}>Last 12 weeks</option>
          </select>
        </label>
      </header>
      <HistoryPlot key={`${role}-${weeks}`} role={role} weeks={weeks} onSessionExpired={onSessionExpired} />
    </section>
  )
}

function HistoryPlot({ role, weeks, onSessionExpired }: SessionAware & { role: string; weeks: Weeks }) {
  const request = useCallback((signal: AbortSignal) => intelligenceApi.history(weeks, role, signal), [role, weeks])
  const { data, error, retry } = useAssessmentLoad(request, onSessionExpired)
  if (!data) return <AssessmentLoad error={error} retry={retry} label="Loading readiness snapshots…" />
  const plotted = data.points.map((point) => ({ ...point, date: Date.parse(point.calculated_at) }))
  return (
    <>
      <p className="intelligence-chart-caption">{data.role.title} v{data.role.version} · Algorithm {data.algorithm_version}</p>
      {plotted.length === 0 ? <p className="intelligence-chart-caption">There are no recorded snapshots in this period.</p> : (
        <>
          {plotted.every((point) => point.index === null) && <p className="intelligence-chart-caption">Readiness is unavailable in this period. The chart shows evidence coverage.</p>}
          {plotted.length === 1 && <p className="intelligence-chart-caption">One snapshot in this period. The chart marks the recorded value.</p>}
          <div className="intelligence-chart">
            <ResponsiveContainer width="100%" height="100%" debounce={60}>
              <LineChart data={plotted} title="Readiness index and coverage by date" margin={{ top: 16, left: 2, right: 24, bottom: 6 }}>
                <CartesianGrid stroke={chartGrid} strokeDasharray="4 5" vertical={false} />
                <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tick={chartInk} width={33} axisLine={false} />
                <XAxis dataKey="date" type="number" domain={[Date.now() - weeks * 7 * 86400000, Date.now()]} tick={chartInk} tickFormatter={(value) => dateFormatter.format(value)} minTickGap={28} />
                <Tooltip {...chartTooltip} labelFormatter={(value) => new Date(Number(value)).toLocaleString('en-IN')} formatter={(value, key) => [key === 'Coverage' ? pct(Number(value)) : quantity(Number(value)), key]} />
                <Legend />
                <Line dataKey="index" name="Readiness index" stroke={chartPrimary} strokeWidth={2} dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
                <Line dataKey="coverage" name="Coverage" stroke={chartSecondary} strokeWidth={2} strokeDasharray="5 4" dot={{ r: 3 }} connectNulls={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <details className="intelligence-details">
            <summary>Readiness history data ({data.points.length})</summary>
            <div className="intelligence-table-scroll" tabIndex={0} role="region" aria-label="Readiness history data table">
              <table className="intelligence-table"><thead><tr><th scope="col">Calculated</th><th scope="col">Index</th><th scope="col">Coverage</th></tr></thead>
                <tbody>{[...data.points].reverse().map((point, index) => <tr key={`${point.calculated_at}-${index}`}>
                  <th scope="row">{new Date(point.calculated_at).toLocaleString('en-IN')}</th>
                  <td>{point.index === null ? 'Insufficient evidence' : quantity(point.index)}</td><td>{pct(point.coverage)}</td>
                </tr>)}</tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </>
  )
}
