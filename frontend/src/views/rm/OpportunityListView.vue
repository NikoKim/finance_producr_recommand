<script setup>
import { onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { Search } from 'lucide-vue-next'
import { rmApi } from '../../api/rm'
import Pagination from '../../components/Pagination.vue'
import { actionLabel } from '../../utils/rmLabels'

const items=ref([]); const pagination=ref({}); const loading=ref(false); const error=ref('')
const filters=reactive({q:'',lifecycle:'',status:'',page:1,pageSize:20})
async function load(){loading.value=true;error.value='';try{const data=await rmApi.opportunities(filters);items.value=data.items;pagination.value=data.pagination}catch(e){error.value=e.message}finally{loading.value=false}}
function search(){filters.page=1;load()}
function friendlyAction(value) { return actionLabel(value) }
onMounted(load)
</script>
<template><div class="view-stack"><form class="filter-bar" @submit.prevent="search"><div class="search-input"><Search :size="16"/><input v-model="filters.q" placeholder="搜索企业、编号或业务"/></div><select v-model="filters.lifecycle"><option value="">全部发展阶段</option><option>初创期</option><option>发展期</option><option>成熟期</option><option>衰退期</option></select><select v-model="filters.status"><option value="">全部状态</option><option>待跟进</option><option>已联系</option><option>需求确认</option><option>成功</option><option>已关闭</option></select><button class="secondary-button">查询</button></form>
  <p v-if="error" class="error-banner">{{ error }}</p><div class="table-wrap"><table><thead><tr><th>企业</th><th>发展阶段</th><th>建议业务</th><th>优先程度</th><th>参考依据</th><th>建议先做什么</th><th>预计提升</th><th>状态</th></tr></thead><tbody><tr v-for="item in items" :key="item.id"><td><RouterLink :to="`/rm/enterprises/${item.enterprise_id}`"><strong>{{ item.enterprise_name }}</strong><small>{{ item.enterprise_id }}</small></RouterLink></td><td><span class="badge">{{ item.lifecycle_stage }}</span><small>判断把握 {{ Math.round(item.lifecycle_confidence*100) }}%</small></td><td>{{ item.product_name }}</td><td><strong>{{ Math.round(item.final_score*100) }}%</strong></td><td><small>同类客户 {{Math.round(item.brec_score*100)}}% · 相似企业 {{Math.round(item.cohort_score*100)}}% · 近期变化 {{Math.round(item.trigger_score*100)}}%</small></td><td>{{ friendlyAction(item.recommended_action) }}</td><td class="positive">+{{(item.uplift_score*100).toFixed(1)}} 分</td><td>{{item.status}}</td></tr><tr v-if="!loading&&!items.length"><td colspan="8" class="empty">没有符合条件的经营机会</td></tr></tbody></table></div><Pagination v-if="pagination.total" :total="pagination.total" :page-size="pagination.pageSize" :current="pagination.page" @change="p=>{filters.page=p;load()}" /></div></template>
