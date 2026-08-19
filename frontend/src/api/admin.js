import { apiRequest } from './client'

function fileBody(file) { const body = new FormData(); body.append('file', file); return body }

export const adminApi = {
  overview: () => apiRequest('/admin/overview'),
  datasets: (params = {}) => apiRequest('/admin/datasets', { params }),
  validateDataset: (file) => apiRequest('/admin/datasets/validate', { method: 'POST', body: fileBody(file), timeout: 120000 }),
  uploadDataset: (file) => apiRequest('/admin/datasets/upload', { method: 'POST', body: fileBody(file), timeout: 120000 }),
  enterprises: (params = {}) => apiRequest('/admin/enterprises', { params }),
  managers: () => apiRequest('/admin/managers'),
  transfer: (payload) => apiRequest('/admin/assignments/transfer', { method: 'POST', body: JSON.stringify(payload) }),
  products: () => apiRequest('/admin/products'),
  updateRule: (code, payload) => apiRequest(`/admin/products/${code}/rule`, { method: 'PATCH', body: JSON.stringify(payload) }),
  productFlow: () => apiRequest('/admin/product-flow'),
  jobs: (params = {}) => apiRequest('/admin/training-jobs', { params }),
  train: (payload) => apiRequest('/admin/training-jobs', { method: 'POST', body: JSON.stringify(payload) }),
  models: (params = {}) => apiRequest('/admin/models', { params }),
  modelDetail: (id) => apiRequest(`/admin/models/${id}`),
  activateModel: (id) => apiRequest(`/admin/models/${id}/activate`, { method: 'POST' }),
  regenerate: () => apiRequest('/admin/recommendations/regenerate', { method: 'POST' }),
  logs: (params = {}) => apiRequest('/admin/logs', { params }),
}
