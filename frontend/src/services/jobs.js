import { api } from './api'

export function saveJobPosting(id, fields) {
  return id ? api.patch(`jobs/mine/${id}/`, fields) : api.post('jobs/mine/', fields)
}

export function changeJobStatus(id, status) {
  return api.post(`jobs/mine/${id}/status/`, { status })
}

export function restoreJob(id) {
  return api.post(`jobs/mine/${id}/restore/`)
}

export function changeSavedJob(id, saved) {
  return saved ? api.delete(`jobs/saved/${id}/`) : api.put(`jobs/saved/${id}/`)
}

export function submitApplication(fields) {
  return api.post('applications/', fields)
}

export function withdrawApplication(id) {
  return api.post(`applications/${id}/withdraw/`)
}

export function reviewApplication(job, id, status) {
  return api.post(`applications/recruiter/${job}/${id}/status/`, { status })
}

export async function fetchResume(id, signal) {
  const { data } = await api.get(`applications/${id}/resume/`, { params: { preview: 1 }, signal })
  const pdf = atob(data.pdf)
  if (!pdf.startsWith('%PDF-')) throw new Error('Invalid resume response')
  return new Blob([Uint8Array.from(pdf, (character) => character.charCodeAt(0))], { type: 'application/pdf' })
}
