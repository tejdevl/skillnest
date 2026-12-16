import { formatMoneyRange } from './money'

export const projectStatuses = {
  DRAFT: 'Draft', OPEN: 'Open', IN_PROGRESS: 'In progress', COMPLETED: 'Completed',
  CANCELLED: 'Cancelled', ARCHIVED: 'Archived',
}
export const proposalStatuses = {
  SUBMITTED: 'Submitted', SHORTLISTED: 'Shortlisted', ACCEPTED: 'Accepted', REJECTED: 'Rejected',
}
export const contractStatuses = { ACTIVE: 'Active', COMPLETED: 'Completed' }
export const submissionStatuses = { SUBMITTED: 'Awaiting review', REVISION_REQUESTED: 'Revision requested', APPROVED: 'Approved' }
export const moneyInput = { type: 'number', min: 0.01, max: 9999999999.99, step: 0.01 }
export const durationInput = { type: 'number', min: 1, max: 32767 }

export function formatMoney(amount, currency) {
  return new Intl.NumberFormat(undefined, {
    style: 'currency', currency, currencyDisplay: 'code', minimumFractionDigits: 2, maximumFractionDigits: 2,
  }).format(amount)
}

export function budgetText(project) {
  return formatMoneyRange(project.budget_min, project.budget_max, project.currency)
}

export function durationText(days) {
  return days === 1 ? '1 day' : `${days} days`
}

export function projectCategory(value) {
  return value.trim().toLowerCase() === 'any' ? 'Any category' : value
}

export const utcToday = () => new Date().toISOString().slice(0, 10)
