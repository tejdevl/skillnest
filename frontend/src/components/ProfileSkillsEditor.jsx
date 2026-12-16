import { useState } from 'react'
import { api } from '../services/api'
import { useApiRequest } from '../hooks/useApiRequest'
import { fieldError, getFormErrors } from '../utils/formErrors'
import { FormField } from './FormFields'
import { JobRequestStatus } from './JobDisplay'
import { SkillChips } from './SkillMatch'

const skillLimit = 50

export function ProfileSkillsEditor({ skills, setSkills, error, busy, creating, setCreating }) {
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [creationError, setCreationError] = useState('')
  const name = query.trim().replace(/\s+/gu, ' ')
  const request = useApiRequest(name ? `skills/?${new URLSearchParams({ search: name, page })}` : null)
  const results = request.data?.results ?? []
  const exactResult = results.some((skill) => skill.name.toLowerCase() === name.toLowerCase())
  const alreadySelected = skills.some((skill) => skill.name.toLowerCase() === name.toLowerCase())

  function select(skill) {
    setSkills((current) => current.some(({ id }) => id === skill.id) ? current : [...current, skill])
    setQuery('')
    setPage(1)
    setCreationError('')
  }

  async function createSkill() {
    setCreationError('')
    setCreating(true)
    try {
      const { data } = await api.post('skills/', { name })
      select(data)
    } catch (err) {
      const errors = getFormErrors(err, 'We couldn’t create this skill. Please try again.')
      setCreationError(fieldError(errors, 'name') || errors.form)
    } finally {
      setCreating(false)
    }
  }

  return (
    <fieldset className="profile-skills" disabled={busy || creating}>
      <legend>Skills</legend>
      <p>Search the shared skill catalog. Save your profile to apply changes to your selected skills.</p>
      <SkillChips skills={skills} label="Selected skills" onRemove={(id) => {
        setSkills((current) => current.filter((skill) => skill.id !== id))
      }} />
      <FormField name="skill-search" label="Search skills" error={error}>
        <input id="skill-search" type="search" value={query} maxLength={60} autoComplete="off"
          aria-invalid={Boolean(error)} aria-describedby={error ? 'skill-search-error' : undefined}
          onKeyDown={(event) => { if (event.key === 'Enter') event.preventDefault() }}
          onChange={(event) => { setQuery(event.target.value); setPage(1); setCreationError('') }} />
      </FormField>
      <JobRequestStatus request={request} subject="skills" />
      {request.data && (
        <>
          {!results.length && <p role="status">No skills found.</p>}
          {results.length > 0 && (
            <ul className="skill-search-results" aria-label="Skill search results">
              {results.map((skill) => {
                const selected = skills.some(({ id }) => id === skill.id)
                return (
                  <li key={skill.id}>
                    <button className="button secondary" type="button" onClick={() => select(skill)}
                      disabled={selected || skills.length >= skillLimit}>
                      {selected ? 'Selected' : 'Add'} {skill.name}
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
          {(request.data.previous || request.data.next) && (
            <div className="company-pagination" aria-label="Skill search pages">
              <button className="button secondary" type="button" disabled={!request.data.previous}
                onClick={() => setPage(page - 1)}>Previous</button>
              <span>Page {page}</span>
              <button className="button secondary" type="button" disabled={!request.data.next}
                onClick={() => setPage(page + 1)}>Next</button>
            </div>
          )}
          {!exactResult && !alreadySelected && (
            <button className="button secondary" type="button" disabled={skills.length >= skillLimit}
              onClick={createSkill}>{creating ? 'Creating…' : `Create “${name}” in the catalog`}</button>
          )}
        </>
      )}
      {skills.length >= skillLimit && <p role="status">You can select up to {skillLimit} skills.</p>}
      {creationError && <p className="form-error" role="alert">{creationError}</p>}
    </fieldset>
  )
}
