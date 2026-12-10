import { ArrowRight, Briefcase, Code2, PenTool } from 'lucide-react'
import { Link } from 'react-router'
import { OpportunityCard } from '../components/OpportunityCard'
import { jobs, projects } from '../utils/opportunities'

function OpportunitySection({ id, title, path, linkText, items }) {
  return (
    <section className="opportunity-section" aria-labelledby={id}>
      <div className="section-heading">
        <h2 id={id}>{title}</h2>
        <Link to={path}>{linkText} <ArrowRight size={16} aria-hidden="true" /></Link>
      </div>
      <div className="listing-grid">
        {items.map((item) => <OpportunityCard key={item.title} item={item} />)}
      </div>
    </section>
  )
}

export function HomePage() {
  return (
    <>
      <section className="hero">
        <div className="shell hero-inner">
          <div>
            <p className="eyebrow">FIND WORK BY SKILL</p>
            <h1>Find work that fits <em>your skills.</em></h1>
            <p className="hero-description">Explore your next full-time role or find a freelance project that puts your strengths to work.</p>
            <div className="hero-actions">
              <Link className="button primary" to="/jobs">Explore jobs <ArrowRight size={18} aria-hidden="true" /></Link>
              <Link className="button secondary" to="/projects">Browse projects</Link>
            </div>
          </div>
          <div className="hero-panel">
            <h2>Explore by skill</h2>
            <Link to="/jobs?skill=React"><span className="skill-icon"><Code2 size={21} aria-hidden="true" /></span><span><strong>Frontend development</strong><small>Jobs using React</small></span><ArrowRight size={17} aria-hidden="true" /></Link>
            <Link to="/projects?skill=Figma"><span className="skill-icon violet"><PenTool size={21} aria-hidden="true" /></span><span><strong>Product design</strong><small>Projects using Figma</small></span><ArrowRight size={17} aria-hidden="true" /></Link>
            <Link to="/jobs?skill=Python"><span className="skill-icon green"><Briefcase size={21} aria-hidden="true" /></span><span><strong>Backend development</strong><small>Jobs using Python</small></span><ArrowRight size={17} aria-hidden="true" /></Link>
          </div>
        </div>
      </section>
      <div className="shell home-listings">
        <OpportunitySection id="featured-jobs" title="Sample jobs" path="/jobs" linkText="View jobs" items={jobs} />
        <OpportunitySection id="freelance-projects" title="Sample freelance projects" path="/projects" linkText="View projects" items={projects} />
      </div>
    </>
  )
}
