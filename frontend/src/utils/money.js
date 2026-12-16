const currencyNames = new Intl.DisplayNames('en', { type: 'currency' })

export function currencyChoices(codes) {
  return Object.fromEntries(codes.map((code) => {
    const name = currencyNames.of(code)
    return [code, name === code ? code : `${code} – ${name}`]
  }))
}

export function formatMoneyRange(minimum, maximum, currency) {
  const format = new Intl.NumberFormat(undefined, {
    style: 'currency', currency, currencyDisplay: 'code', minimumFractionDigits: 0, maximumFractionDigits: 2,
  })
  if (Number(minimum) === Number(maximum)) return format.format(minimum)
  return format.formatRange?.(minimum, maximum) ?? `${format.format(minimum)} – ${format.format(maximum)}`
}
