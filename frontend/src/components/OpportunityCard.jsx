import { Briefcase, MapPin } from 'lucide-react'

export function OpportunityCard({ item }) {
  return (
    <article className="listing">
      <div className="listing-heading">
        <span className={'monogram ' + item.color} aria-hidden="true">{item.company.slice(0, 2)}</span>
        <div><h3>{item.title}</h3><p>{item.company}</p></div>
      </div>
      <div className="listing-meta">
        <span><MapPin size={15} aria-hidden="true" />{item.location}</span>
        <span><Briefcase size={15} aria-hidden="true" />{item.type}</span>
      </div>
      <ul className="tags" aria-label="Skills">
        {item.skills.map((skill) => <li key={skill}>{skill}</li>)}
      </ul>
    </article>
  )
}
