import { api } from './api'

export function saveCompany(slug, fields) {
  return slug
    ? api.patch(`companies/${encodeURIComponent(slug)}/`, fields)
    : api.post('companies/', fields)
}

export function archiveCompany(slug) {
  return api.delete(`companies/${encodeURIComponent(slug)}/`)
}

export function restoreCompany(slug) {
  return api.post(`companies/mine/${encodeURIComponent(slug)}/restore/`)
}

export function permanentlyDeleteCompany(slug) {
  return api.delete(`companies/mine/${encodeURIComponent(slug)}/permanent-delete/`)
}
