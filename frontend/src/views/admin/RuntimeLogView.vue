<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { adminApi } from '../../api/admin'
const items=ref([]);const level=ref('');const error=ref('');let timer
async function load(){try{items.value=(await adminApi.logs({level:level.value,pageSize:100})).items}catch(e){error.value=e.message}}
onMounted(()=>{load();timer=setInterval(load,5000)});onBeforeUnmount(()=>clearInterval(timer))
</script>
<template><div class="view-stack"><div class="filter-bar"><select v-model="level" @change="load"><option value="">全部级别</option><option>INFO</option><option>WARNING</option><option>ERROR</option></select><span class="auto-refresh"><i></i>每5秒自动刷新</span><button class="icon-button" title="立即刷新" @click="load"><RefreshCw :size="17"/></button></div><p v-if="error" class="error-banner">{{error}}</p><div class="log-list"><div v-for="item in items" :key="item.id" class="log-row"><time>{{item.created_at.slice(0,19).replace('T',' ')}}</time><b :class="item.level.toLowerCase()">{{item.level}}</b><code>{{item.event}}</code><span>{{item.message}}</span><small>{{item.trace_id}}</small></div></div></div></template>
