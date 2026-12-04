import { ArrowLeft, ArrowRight, Search } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { assessmentApi } from '../../api/assessments'
import type { Category, DifficultyFilter } from '../../api/assessments'
import { pageHref } from '../../navigation'
import {
  AssessmentHeading, AssessmentLoad, dateLabel, difficulties, duration, resultHref, titleCase, useAssessmentLoad,
} from './shared'
import type { SessionAware } from './shared'

export function HistoryPage({ onSessionExpired }: SessionAware) {
  const [search, setSearch] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [category, setCategory] = useState<Category | ''>('')
  const [topic, setTopic] = useState('')
  const [difficulty, setDifficulty] = useState<DifficultyFilter | ''>('')
  const [page, setPage] = useState(1)
  const { data: catalog } = useAssessmentLoad(assessmentApi.catalog, onSessionExpired)

  const request = useCallback((signal: AbortSignal) => {
    const params = new URLSearchParams({ page: String(page) })
    if (search) params.set('search', search)
    if (category) params.set('category', category)
    if (topic) params.set('topic', topic)
    if (difficulty) params.set('difficulty', difficulty)
    return assessmentApi.history(params, signal)
  }, [page, search, category, topic, difficulty])

  const { data, error, retry } = useAssessmentLoad(request, onSessionExpired)
  const pages = data ? Math.max(1, Math.ceil(data.count / data.page_size)) : 1
  const topics = catalog?.topics.filter((entry) => !category || entry.category === category) ?? []

  function submitSearch(event: FormEvent) {
    event.preventDefault()
    setSearch(searchInput.trim())
    setPage(1)
  }

  return (
    <>
      <AssessmentHeading title="Assessment history" detail="Search and review your completed assessments.">
        <a className="secondary-button" href={pageHref('assessments')}>New assessment <ArrowRight size={16} aria-hidden="true" /></a>
      </AssessmentHeading>
      <section className="panel assessment-panel history-panel">
        <form className="history-filters" onSubmit={submitSearch}>
          <div className="assessment-field">
            <label htmlFor="history-search">Search</label>
            <span className="history-search">
              <input
                id="history-search" type="search" placeholder="Assessment name" value={searchInput} maxLength={100}
                onChange={(event) => setSearchInput(event.currentTarget.value)}
              />
              <button className="icon-button" type="submit" aria-label="Search history"><Search size={17} aria-hidden="true" /></button>
            </span>
          </div>
          <div className="assessment-field">
            <label htmlFor="history-category">Category</label>
            <select id="history-category" value={category} onChange={(event) => { setCategory(event.currentTarget.value as Category | ''); setTopic(''); setPage(1) }}>
              <option value="">All categories</option><option value="aptitude">Aptitude</option><option value="technical">Technical</option>
            </select>
          </div>
          <div className="assessment-field">
            <label htmlFor="history-topic">Topic</label>
            <select id="history-topic" value={topic} onChange={(event) => { setTopic(event.currentTarget.value); setPage(1) }}>
              <option value="">All topics</option>
              {topics.map((entry) => <option key={entry.slug} value={entry.slug}>{entry.name}</option>)}
            </select>
          </div>
          <div className="assessment-field">
            <label htmlFor="history-difficulty">Difficulty</label>
            <select id="history-difficulty" value={difficulty} onChange={(event) => { setDifficulty(event.currentTarget.value as DifficultyFilter | ''); setPage(1) }}>
              <option value="">All difficulties</option>
              <option value="mixed">Mixed</option>
              {difficulties.map((level) => <option key={level} value={level}>{titleCase(level)}</option>)}
            </select>
          </div>
        </form>
        {!data || error ? <AssessmentLoad error={error} retry={retry} label="Loading history…" /> : (
          <>
            {data.entries.length ? (
              <div className="history-scroll" tabIndex={0} aria-label="Completed assessments">
                <table className="history-table">
                  <thead><tr><th>Assessment</th><th>Difficulty</th><th>Completed</th><th>Score</th><th>Accuracy</th><th>Duration</th><th>Review</th></tr></thead>
                  <tbody>
                    {data.entries.map((entry) => (
                      <tr key={entry.id}>
                        <td><strong>{entry.title}</strong><small>{titleCase(entry.configuration.category)} · {entry.topic_name ?? 'Mixed topics'}</small></td>
                        <td>{titleCase(entry.configuration.difficulty)}</td>
                        <td>{dateLabel(entry.completed_at)}</td>
                        <td><strong>{entry.result.score}%</strong></td>
                        <td>{entry.result.accuracy}%</td>
                        <td>{duration(entry.result.duration_seconds)}</td>
                        <td><a className="text-link" href={resultHref(entry.id)}>View results</a></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : <p className="assessment-muted section-note">No completed assessments match this view.</p>}
            <div className="history-pagination">
              <span className="assessment-muted" role="status">{data.count} completed · Page {data.page} of {pages}</span>
              <div className="question-tools">
                <button className="secondary-button" type="button" disabled={page <= 1} onClick={() => setPage(page - 1)}><ArrowLeft size={15} aria-hidden="true" /> Previous</button>
                <button className="secondary-button" type="button" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next <ArrowRight size={15} aria-hidden="true" /></button>
              </div>
            </div>
          </>
        )}
      </section>
    </>
  )
}
