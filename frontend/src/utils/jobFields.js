import { formatMoneyRange } from './money'

export const workModes = { ONSITE: 'On-site', HYBRID: 'Hybrid', REMOTE: 'Remote' }
export const employmentTypes = {
  FULL_TIME: 'Full-time', PART_TIME: 'Part-time', CONTRACT: 'Contract', INTERNSHIP: 'Internship', TEMPORARY: 'Temporary',
}
export const salaryPeriods = { HOURLY: 'Hour', MONTHLY: 'Month', YEARLY: 'Year' }
export const jobStatuses = { DRAFT: 'Draft', PUBLISHED: 'Published', CLOSED: 'Closed', ARCHIVED: 'Archived' }
export const applicationStatuses = {
  APPLIED: 'Applied', SHORTLISTED: 'Shortlisted', ACCEPTED: 'Accepted', REJECTED: 'Rejected', WITHDRAWN: 'Withdrawn',
}
export const reviewActions = { SHORTLISTED: 'Shortlist', ACCEPTED: 'Accept', REJECTED: 'Reject' }
export const jobActions = { PUBLISHED: 'Publish', CLOSED: 'Close', ARCHIVED: 'Archive' }
export const MAX_RESUME_BYTES = 5 * 1024 * 1024

export { displayDate } from './dates'

export function jobError(error, fallback) {
  const response = error.response
  const detail = response?.data?.detail
  return response?.status < 500 && typeof detail === 'string' ? detail : fallback
}

export function salaryText(job) {
  if (job.salary_min == null) return 'Salary undisclosed'
  const range = formatMoneyRange(job.salary_min, job.salary_max, job.currency)
  return `${range} / ${salaryPeriods[job.salary_period]?.toLowerCase()}`
}
