export function SkillChips({ skills, label, onRemove }) {
  if (!skills.length) return null
  return (
    <ul className="tags" aria-label={label}>
      {skills.map((skill) => (
        <li key={skill.id}>
          {onRemove ? (
            <button type="button" className="skill-chip-remove" aria-label={`Remove ${skill.name}`}
              onClick={() => onRemove(skill.id)}>{skill.name} <span aria-hidden="true">×</span></button>
          ) : skill.name}
        </li>
      ))}
    </ul>
  )
}

export function SkillMatch({ match, title = 'Skill compatibility' }) {
  if (!match) return null
  const { match_percentage: percentage, matched_skills: matched, missing_skills: missing } = match
  return (
    <div className="skill-match">
      <p><strong>{title}</strong> <span className="job-badge">{percentage === null ? 'Unscored' : `${percentage}% match`}</span></p>
      {percentage === null ? <p>No required skills listed.</p> : (
        <dl>
          <div><dt>Matched skills</dt><dd>{matched.length ? <SkillChips skills={matched} label="Matched skills" /> : 'None'}</dd></div>
          <div><dt>Missing skills</dt><dd>{missing.length ? <SkillChips skills={missing} label="Missing skills" /> : 'None'}</dd></div>
        </dl>
      )}
    </div>
  )
}
