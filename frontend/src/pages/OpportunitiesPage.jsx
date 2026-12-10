import { Link, useSearchParams } from 'react-router'
import { OpportunityCard } from '../components/OpportunityCard'

export function OpportunitiesPage({ title, items }) {
  const [params] = useSearchParams()
  const skill = params.get('skill')?.trim()
  const filtered = skill
    ? items.filter((item) => item.skills.some((tag) => tag.toLowerCase() === skill.toLowerCase()))
    : items

  return (
    <section className="shell interior">
      <h1>{title}</h1>
      {skill && <p>Skill filter: <strong>{skill}</strong> · <Link to=".">Clear filter</Link></p>}
      {filtered.length ? (
        <div className="listing-grid">
          {filtered.map((item) => <OpportunityCard key={item.title} item={item} />)}
        </div>
      ) : <p>No sample listings match this skill.</p>}
    </section>
  )
}
