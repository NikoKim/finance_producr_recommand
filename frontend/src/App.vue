<script setup>
import { onBeforeUnmount, onMounted } from 'vue'
import { RouterView } from 'vue-router'
import { useRouter } from 'vue-router'
import { useSessionStore } from './stores/session'

const router = useRouter()
const session = useSessionStore()
function expired() { session.logout(); router.push('/login') }
onMounted(() => window.addEventListener('auth-expired', expired))
onBeforeUnmount(() => window.removeEventListener('auth-expired', expired))
</script>

<template>
  <RouterView />
</template>
