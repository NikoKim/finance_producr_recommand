import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { apiRequest } from '../api/client'

export const useSessionStore = defineStore('session', () => {
  const token = ref(localStorage.getItem('session-token') || '')
  const user = ref(JSON.parse(localStorage.getItem('session-user') || 'null'))
  const isAuthenticated = computed(() => Boolean(token.value && user.value))
  const role = computed(() => user.value?.role || '')
  const displayName = computed(() => user.value?.displayName || '')
  const userLabel = computed(() => user.value ? `${user.value.role === 'admin' ? '模型维护员' : '客户经理'} / ${user.value.team || '未分组'}` : '')

  async function login(username, password) {
    const payload = await apiRequest('/auth/login', { method: 'POST', body: JSON.stringify({ username, password }), anonymous: true })
    token.value = payload.token
    user.value = payload.user
    localStorage.setItem('session-token', token.value)
    localStorage.setItem('session-user', JSON.stringify(user.value))
    return payload.user
  }
  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem('session-token')
    localStorage.removeItem('session-user')
  }
  return { token, user, role, displayName, userLabel, isAuthenticated, login, logout }
})
