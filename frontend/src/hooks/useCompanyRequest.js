import { useApiRequest } from './useApiRequest'

export function useCompanyRequest(path) {
  return useApiRequest(path === null ? null : `companies/${path}`)
}
