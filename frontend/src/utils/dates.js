const dateParts = { day: 'numeric', month: 'short', year: 'numeric' }
const utcDate = new Intl.DateTimeFormat('en-GB', { ...dateParts, timeZone: 'UTC' })
const localDateTime = new Intl.DateTimeFormat('en-GB', { ...dateParts, hour: 'numeric', minute: '2-digit' })

export function displayDate(value) {
  return utcDate.format(new Date(value))
}

export function displayDateTime(value) {
  return localDateTime.format(new Date(value))
}
