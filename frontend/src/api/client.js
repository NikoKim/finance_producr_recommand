const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api'

export async function apiRequest(path, options = {}) {
  const url = new URL(`${API_BASE_URL}${path}`, window.location.origin)
  Object.entries(options.params || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, value)
  })
  const { params: _params, timeout = 30000, anonymous = false, ...fetchOptions } = options
  const controller = new AbortController()
  const timeoutId = setTimeout(() => controller.abort(), timeout)
  const headers = { ...(options.headers || {}) }
  const token = localStorage.getItem('session-token')
  if (!anonymous && token) headers.Authorization = `Bearer ${token}`
  if (!(options.body instanceof FormData)) headers['Content-Type'] = 'application/json'
  try {
    const response = await fetch(url, { ...fetchOptions, headers, signal: options.signal || controller.signal })
    if (!response.ok) {
      let detail = `请求失败（${response.status}）`
      try {
        const payload = await response.json()
        detail = typeof payload.detail === 'string' ? payload.detail : detail
      } catch { /* use status fallback */ }
      if (response.status === 401 && !anonymous) window.dispatchEvent(new Event('auth-expired'))
      const error = new Error(detail)
      error.status = response.status
      throw error
    }
    return response.status === 204 ? null : response.json()
  } catch (error) {
    if (error.name === 'AbortError') throw new Error('请求超时，请稍后重试')
    throw error
  } finally { clearTimeout(timeoutId) }
}
