<script setup>
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { BarChart3, Boxes, Building2, Database, GitBranch, LayoutDashboard, ListChecks, LogOut, Settings2, TerminalSquare, UserCog } from 'lucide-vue-next'
import { useSessionStore } from '../stores/session'

const route = useRoute(); const router = useRouter(); const session = useSessionStore()
const groups = [
  { label: '运行总览', items: [{ to: '/admin/overview', label: '系统概览', icon: LayoutDashboard }] },
  { label: '数据与企业', items: [{ to: '/admin/datasets', label: '数据集', icon: Database }, { to: '/admin/enterprises', label: '企业管理', icon: Building2 }] },
  { label: '产品与推荐', items: [{ to: '/admin/products', label: '产品与规则', icon: Settings2 }, { to: '/admin/product-flow', label: '产品迁移', icon: GitBranch }] },
  { label: '模型运维', items: [{ to: '/admin/training', label: '模型训练', icon: ListChecks }, { to: '/admin/models', label: '模型评估', icon: BarChart3 }, { to: '/admin/logs', label: '运行日志', icon: TerminalSquare }] },
]
const title = computed(() => route.meta.title || '系统概览')
function logout() { session.logout(); router.push('/login') }
</script>

<template><div class="app-shell admin-shell">
  <aside class="sidebar admin-sidebar">
    <div class="brand"><Boxes :size="22" /><div><strong>推荐模型控制台</strong><span>维护后台</span></div></div>
    <nav v-for="group in groups" :key="group.label" class="main-nav nav-group"><div class="nav-label">{{ group.label }}</div><RouterLink v-for="link in group.items" :key="link.to" :to="link.to" class="nav-item"><component :is="link.icon" :size="18" /><span>{{ link.label }}</span></RouterLink></nav>
    <div class="sidebar-user"><div class="avatar"><UserCog :size="17" /></div><div><strong>{{ session.displayName }}</strong><span>{{ session.userLabel }}</span></div></div>
    <button class="nav-item logout" @click="logout"><LogOut :size="18" /><span>退出登录</span></button>
  </aside>
  <section class="main-column"><header class="topbar"><div><span>维护后台 / {{ title }}</span><h1>{{ title }}</h1></div><div class="environment"><i></i>Demo 环境</div></header><main class="page-content"><RouterView /></main></section>
</div></template>
