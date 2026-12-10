export function fieldError(errors, name) {
  const error = errors[name]
  return Array.isArray(error) ? error.join(' ') : error
}

export function getFormErrors(error, fallback) {
  const response = error.response?.data
  if (error.response?.status === 400 && response && typeof response === 'object' && !Array.isArray(response)) {
    return { ...response, form: fieldError(response, 'non_field_errors') || fallback }
  }
  return { form: fallback }
}
