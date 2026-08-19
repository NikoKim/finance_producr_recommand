import { apiRequest } from './client'

export const rmApi = {
  metadata: () => apiRequest('/rm/metadata'),
  dashboard: () => apiRequest('/rm/dashboard'),
  opportunities: (params = {}) => apiRequest('/rm/opportunities', { params }),
  createEnterprise: (payload) => apiRequest('/rm/enterprises', { method: 'POST', body: JSON.stringify(payload), timeout: 60000 }),
  enterprise: (id) => apiRequest(`/rm/enterprises/${id}`),
  addBusiness: (id, payload) => apiRequest(`/rm/enterprises/${id}/businesses`, { method: 'POST', body: JSON.stringify(payload) }),
  updateBusiness: (id, code, payload) => apiRequest(`/rm/enterprises/${id}/businesses/${code}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  addFeedback: (id, payload) => apiRequest(`/rm/recommendations/${id}/feedback`, { method: 'POST', body: JSON.stringify(payload) }),
  updateRecommendation: (id, payload) => apiRequest(`/rm/recommendations/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  feedback: (params = {}) => apiRequest('/rm/feedback', { params }),
}
