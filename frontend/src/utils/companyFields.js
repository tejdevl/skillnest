export const companySizes = {
  1: '1 employee',
  '2-10': '2–10 employees',
  '11-50': '11–50 employees',
  '51-200': '51–200 employees',
  '201-500': '201–500 employees',
  '501-1000': '501–1,000 employees',
  '1001+': '1,001+ employees',
}

export function isCompanyWebsite(value) {
  return /^https?:\/\/[^/\s]/i.test(value) && !/\s/.test(value) && URL.canParse(value)
}
