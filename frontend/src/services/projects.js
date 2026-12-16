import { api } from './api'

export function saveProject(id, fields) {
  return id ? api.patch(`projects/mine/${id}/`, fields) : api.post('projects/mine/', fields)
}

export function changeProjectStatus(id, status, proposalDeadline) {
  return api.post(`projects/mine/${id}/status/`, { status, proposal_deadline: proposalDeadline })
}

export function restoreProject(id) {
  return api.post(`projects/mine/${id}/restore/`)
}

export function deleteProject(id, title, mode) {
  return api.delete(`projects/mine/${id}/delete/`, { data: { title, mode } })
}

export function changeSavedProject(id, saved) {
  const path = `projects/saved/${id}/`
  return saved ? api.delete(path) : api.put(path)
}

export function submitProposal(id, fields) {
  return api.post(`projects/${id}/proposals/`, fields)
}

export function reviewProposal(id, proposalId, status) {
  return api.post(`projects/mine/${id}/proposals/${proposalId}/status/`, { status })
}

export function submitWork(id, fields) {
  return api.post(`projects/contracts/${id}/submissions/`, fields)
}

export function reviewWork(id, submissionId, fields) {
  return api.post(`projects/contracts/${id}/submissions/${submissionId}/review/`, fields)
}
