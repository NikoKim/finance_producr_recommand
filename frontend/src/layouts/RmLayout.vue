<script setup>
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { Building2, ClipboardCheck, LayoutDashboard, ListTodo, LogOut, Plus, UserRound } from 'lucide-vue-next'
import { useSessionStore } from '../stores/session'

const route = useRoute(); const router = useRouter(); const session = useSessionStore()
const links = [
  { to: '/rm/dashboard', label: '经营工作台', icon: LayoutDashboard },
  { to: '/rm/opportunities', label: '业务机会', icon: ListTodo },
  { to: '/rm/enterprises/new', label: '新增企业', icon: Plus },
  { to: '/rm/feedback', label: '活动反馈', icon: ClipboardCheck },
]
const title = computed(() => route.meta.title || '经营工作台')
function logout() { session.logout(); router.push('/login') }
</script>

<template><div class="app-shell">
  <aside class="sidebar">
    <div class="brand"><Building2 :size="22" /><div><strong>租赁企业经营助手</strong><span>客户经理端</span></div></div>
    <nav class="main-nav"><RouterLink v-for="link in links" :key="link.to" :to="link.to" class="nav-item"><component :is="link.icon" :size="18" /><span>{{ link.label }}</span></RouterLink></nav>
    <div class="sidebar-user"><div class="avatar"><UserRound :size="17" /></div><div><strong>{{ session.displayName }}</strong><span>{{ session.userLabel }}</span></div></div>
    <button class="nav-item logout" @click="logout"><LogOut :size="18" /><span>退出登录</span></button>
  </aside>
  <section class="main-column"><header class="topbar"><div><span>客户经理 / {{ title }}</span><h1>{{ title }}</h1></div></header><main class="page-content"><RouterView /></main></section>
</div></template>
