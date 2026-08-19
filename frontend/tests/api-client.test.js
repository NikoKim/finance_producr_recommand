import { afterEach, describe, expect, it, vi } from 'vitest'
import { apiRequest } from '../src/api/client.js'

afterEach(() => vi.unstubAllGlobals())

describe('apiRequest', () => {
  it('serializes server filters and returns JSON', async () => {
    localStorage.setItem('session-token', 'test-token')
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [] }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)
    await apiRequest('/admin/logs', { params: { page: 2, q: '训练' } })
    expect(fetchMock.mock.calls[0][0].searchParams.get('page')).toBe('2')
    expect(fetchMock.mock.calls[0][0].searchParams.get('q')).toBe('训练')
    expect(fetchMock.mock.calls[0][1].headers.Authorization).toBe('Bearer test-token')
  })

  it('exposes the backend detail instead of a raw response body', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: '业务规则冲突' }), { status: 422, headers: { 'Content-Type': 'application/json' } })))
    await expect(apiRequest('/rm/opportunities')).rejects.toThrow('业务规则冲突')
  })
})
