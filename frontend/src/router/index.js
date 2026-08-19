import { createRouter, createWebHistory } from 'vue-router'
import LoginView from '../views/LoginView.vue'
import RmLayout from '../layouts/RmLayout.vue'
import AdminLayout from '../layouts/AdminLayout.vue'
import RmDashboardView from '../views/rm/RmDashboardView.vue'
import OpportunityListView from '../views/rm/OpportunityListView.vue'
import EnterpriseCreateView from '../views/rm/EnterpriseCreateView.vue'
import EnterpriseDetailView from '../views/rm/EnterpriseDetailView.vue'
import FeedbackView from '../views/rm/FeedbackView.vue'
import AdminOverviewView from '../views/admin/AdminOverviewView.vue'
import DatasetView from '../views/admin/DatasetView.vue'
import EnterpriseManagementView from '../views/admin/EnterpriseManagementView.vue'
import ProductRuleView from '../views/admin/ProductRuleView.vue'
import ProductFlowView from '../views/admin/ProductFlowView.vue'
import TrainingView from '../views/admin/TrainingView.vue'
import ModelView from '../views/admin/ModelView.vue'
import RuntimeLogView from '../views/admin/RuntimeLogView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: LoginView, meta: { public: true, title: '登录' } },
    { path: '/', redirect: '/rm/dashboard' },
    { path: '/rm', component: RmLayout, meta: { role: 'rm' }, children: [
      { path: '', redirect: '/rm/dashboard' },
      { path: 'dashboard', component: RmDashboardView, meta: { role: 'rm', title: '经营工作台' } },
      { path: 'opportunities', component: OpportunityListView, meta: { role: 'rm', title: '业务机会' } },
      { path: 'enterprises/new', component: EnterpriseCreateView, meta: { role: 'rm', title: '新增企业' } },
      { path: 'enterprises/:enterpriseId', component: EnterpriseDetailView, meta: { role: 'rm', title: '企业详情' } },
      { path: 'feedback', component: FeedbackView, meta: { role: 'rm', title: '活动反馈' } },
    ] },
    { path: '/admin', component: AdminLayout, meta: { role: 'admin' }, children: [
      { path: '', redirect: '/admin/overview' },
      { path: 'overview', component: AdminOverviewView, meta: { role: 'admin', title: '系统概览' } },
      { path: 'datasets', component: DatasetView, meta: { role: 'admin', title: '数据集' } },
      { path: 'enterprises', component: EnterpriseManagementView, meta: { role: 'admin', title: '企业管理' } },
      { path: 'products', component: ProductRuleView, meta: { role: 'admin', title: '产品与规则' } },
      { path: 'product-flow', component: ProductFlowView, meta: { role: 'admin', title: '产品迁移' } },
      { path: 'training', component: TrainingView, meta: { role: 'admin', title: '模型训练' } },
      { path: 'models', component: ModelView, meta: { role: 'admin', title: '模型评估' } },
      { path: 'logs', component: RuntimeLogView, meta: { role: 'admin', title: '运行日志' } },
    ] },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach((to) => {
  if (to.meta.public) return true
  const token = localStorage.getItem('session-token')
  const user = JSON.parse(localStorage.getItem('session-user') || 'null')
  if (!token || !user) return '/login'
  if (to.meta.role && user.role !== to.meta.role) return user.role === 'admin' ? '/admin/overview' : '/rm/dashboard'
  return true
})

export default router
