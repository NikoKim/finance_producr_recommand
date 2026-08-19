<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Building2, LogIn } from 'lucide-vue-next'
import { useSessionStore } from '../stores/session'

const router = useRouter(); const session = useSessionStore()
const username = ref('linxiaoyu'); const password = ref('demo123'); const loading = ref(false); const error = ref('')
function fill(user, pass) { username.value = user; password.value = pass }
async function submit() {
  loading.value = true; error.value = ''
  try { const user = await session.login(username.value, password.value); router.push(user.role === 'admin' ? '/admin/overview' : '/rm/dashboard') }
  catch (e) { error.value = e.message } finally { loading.value = false }
}
</script>
<template><main class="login-page"><section class="login-panel">
  <div class="login-brand"><Building2 :size="28" /><div><h1>租赁企业经营助手</h1><p>生命周期感知的下一业务与经营活动推荐</p></div></div>
  <form @submit.prevent="submit" class="form-stack"><label>用户名<input v-model.trim="username" autocomplete="username" required /></label><label>密码<input v-model="password" type="password" autocomplete="current-password" required /></label><p v-if="error" class="error-banner">{{ error }}</p><button class="primary-button" :disabled="loading"><LogIn :size="17" />{{ loading ? '登录中…' : '登录' }}</button></form>
  <div class="demo-accounts"><span>演示账号</span><button @click="fill('linxiaoyu','demo123')">客户经理</button><button @click="fill('admin','admin123')">模型维护员</button></div>
</section></main></template>
