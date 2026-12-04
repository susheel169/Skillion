import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { chartCursor, chartGrid, chartInk, chartPrimary, chartTooltip, chartTertiary } from '../../components/ui/chart-theme'
import type { RecruitmentReport } from '../../api/recruitment'

export default function ReportChart({ report }: { report: RecruitmentReport }) {
  const rounds = report.objective_rounds.map((item) => ({
    name: item.position === 1 ? 'Aptitude' : 'Technical',
    score: item.assessment.result.score, cutoff: item.cutoff,
  }))
  const topics = report.topics.map((row) => ({ name: row.label, score: row.score }))
  return (
    <div className="recruitment-report-charts">
      <section className="panel assessment-panel">
        <h2>Score and simulated cutoff</h2>
        <div className="round-report-chart">
          <ResponsiveContainer width="100%" height="100%" debounce={60}>
            <BarChart data={rounds} margin={{ left: 0, right: 8, top: 12 }}>
              <CartesianGrid vertical={false} stroke={chartGrid} strokeDasharray="4 5" />
              <YAxis domain={[0, 100]} unit="%" width={43} tick={chartInk} />
              <XAxis dataKey="name" tick={chartInk} />
              <Tooltip {...chartTooltip} cursor={chartCursor} formatter={(value) => `${value}%`} />
              <Legend />
              <Bar dataKey="score" name="Score" fill={chartPrimary} maxBarSize={34} isAnimationActive={false} />
              <Bar dataKey="cutoff" name="Simulated cutoff" fill={chartTertiary} maxBarSize={34} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
      <section className="panel assessment-panel">
        <h2>Score by topic</h2>
        <div style={{ height: Math.max(170, topics.length * 27 + 35) }}>
          <ResponsiveContainer width="100%" height="100%" debounce={60}>
            <BarChart data={topics} layout="vertical" margin={{ right: 10, top: 12 }}>
              <CartesianGrid horizontal={false} stroke={chartGrid} strokeDasharray="4 5" />
              <XAxis type="number" domain={[0, 100]} unit="%" tick={chartInk} />
              <YAxis type="category" dataKey="name" width={100} tick={chartInk}
                tickFormatter={(value: string) => value.length > 16 ? `${value.slice(0, 15)}…` : value} />
              <Tooltip {...chartTooltip} cursor={chartCursor} formatter={(value) => [`${value}%`, 'Score']} />
              <Bar dataKey="score" fill={chartPrimary} maxBarSize={14} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  )
}
