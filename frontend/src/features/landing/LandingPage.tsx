import { ArrowDown, ArrowUpRight, Building2, Check, ClipboardCheck, Compass, ScanLine, Workflow } from 'lucide-react'
import { useEffect } from 'react'
import { Brand } from '../../components/ui/primitives'
import { ThemeControl } from '../../components/ui/Popover'
import { pageHref } from '../../navigation'

const cards = [
  { title: 'Practice with a purpose', text: 'Build aptitude and technical foundations with timed or untimed assessments. Review the explanation behind each result.', icon: ClipboardCheck },
  { title: 'Compare career roles', text: 'Explore six role benchmarks. See which competencies have evidence, where gaps remain, and what is still unmeasured.', icon: Compass },
  { title: 'Rehearse recruitment', text: 'Work through aptitude, technical and written interview rounds. Review simulated cutoffs and the evidence behind each outcome.', icon: Workflow },
  { title: 'Support a cohort', text: 'Authorized faculty and placement officers can review cohort preparation, assign training, and export privacy-protected reports.', icon: Building2 },
]

export function EvidenceGraphic({ small = false }: { small?: boolean }) {
  return <div className={`signal-graphic${small ? ' signal-graphic-small' : ''}`} aria-hidden="true">
    <div className="signal-grid" />
    <div className="signal-orbits">
      <i className="signal-orbit signal-orbit-outer" /><i className="signal-orbit signal-orbit-middle" /><i className="signal-orbit signal-orbit-inner" />
      <div className="signal-axis signal-axis-x" /><div className="signal-axis signal-axis-y" />
      <div className="signal-diamond"><ScanLine size={43} strokeWidth={1.15} /></div>
      <i className="signal-point signal-point-top" /><i className="signal-point signal-point-right" /><i className="signal-point signal-point-bottom" />
    </div>
  </div>
}

export function LandingPage({ workspace, section }: { workspace?: string; section: string | null }) {
  useEffect(() => {
    if (!section) return
    const target = document.getElementById(`landing-${section}`)
    target?.scrollIntoView({ block: 'start' })
    target?.focus({ preventScroll: true })
  }, [section])
  const access = workspace ?? pageHref('login')
  return <div className="public-site">
    <a className="skip-link" href="#landing-main" onClick={(event) => { event.preventDefault(); document.getElementById('landing-main')?.focus() }}>Skip to content</a>
    <header className="public-header">
      <div className="public-container public-nav">
        <Brand />
        <nav aria-label="Product">
          <a href="#/home?section=features">Features</a>
          <a href="#/home?section=method">How it works</a>
        </nav>
        <div className="public-actions">
          <ThemeControl />
          <a className="secondary-button" href={access}>{workspace ? 'Open workspace' : 'Sign in'}</a>
        </div>
      </div>
    </header>
    <main className="public-container" id="landing-main" tabIndex={-1}>
      <section className="public-hero">
        <div className="public-copy">
          <span className="public-kicker"><span /> Placement readiness intelligence</span>
          <h1 id="page-heading" tabIndex={-1}>Prepare smarter.<br /><em>Go further.</em></h1>
          <p>Turn assessments and recruitment practice into measurable progress. See the evidence for your target role and know what to work on next.</p>
          <div className="public-hero-actions">
            <a className="primary-button" href={workspace ?? pageHref('register')}>{workspace ? 'Open your workspace' : 'Create student account'} <ArrowUpRight size={18} aria-hidden="true" /></a>
            <a className="text-link" href="#/home?section=method">Explore the workflow <ArrowDown size={15} aria-hidden="true" /></a>
          </div>
        </div>
        <figure className="public-visual" aria-label="Readiness methodology diagram">
          <div className="visual-header"><span className="visual-light" /><figcaption>The readiness model</figcaption></div>
          <EvidenceGraphic />
          <ol className="signal-sequence">
            <li><span className="sequence-symbol"><ClipboardCheck size={15} aria-hidden="true" /></span><div><strong>Collect evidence</strong><small>Scored responses</small></div></li>
            <li><span className="sequence-symbol"><Compass size={15} aria-hidden="true" /></span><div><strong>Check coverage</strong><small>Role competencies</small></div></li>
            <li><span className="sequence-symbol"><Workflow size={15} aria-hidden="true" /></span><div><strong>Plan practice</strong><small>Focused next steps</small></div></li>
          </ol>
        </figure>
      </section>

      <section className="public-band" id="landing-features" tabIndex={-1} aria-labelledby="features-heading">
        <div className="public-section-head"><h2 id="features-heading">One workspace for placement preparation</h2><p>Go from your first diagnostic to a guided study plan, with the evidence visible at each step.</p></div>
        <div className="public-feature-grid">
          {cards.map(({ title, text, icon: Icon }) => <article className="public-feature" key={title}>
            <span className="feature-icon"><Icon size={21} aria-hidden="true" /></span><h3>{title}</h3><p>{text}</p>
          </article>)}
        </div>
      </section>

      <section className="public-method" id="landing-method" tabIndex={-1} aria-labelledby="method-heading">
        <div>
          <h2 id="method-heading">A score you can trace to evidence.</h2>
          <p>A readiness index becomes available when enough distinct, scored questions cover the critical competencies for your chosen role. It measures preparation against internal benchmarks.</p>
          <a className="secondary-button" href={access}>{workspace ? 'Open workspace' : 'Sign in'} <ArrowUpRight size={16} aria-hidden="true" /></a>
        </div>
        <ul>
          <li><Check size={17} aria-hidden="true" /><span>Recent and harder questions carry more weight.</span></li>
          <li><Check size={17} aria-hidden="true" /><span>The latest valid response to each question counts once.</span></li>
          <li><Check size={17} aria-hidden="true" /><span>Hiring outcomes and practical workplace skills are outside the index.</span></li>
        </ul>
      </section>
    </main>
    <footer className="public-footer">
      <div className="public-container"><Brand /><p>Evidence-based preparation for campus recruitment.</p><a className="text-link" href="#/home?section=features">Features</a></div>
    </footer>
  </div>
}
