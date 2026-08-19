<script setup>
import { onMounted, ref } from 'vue'
import { rmApi } from '../../api/rm'
import Pagination from '../../components/Pagination.vue'
import { actionLabel, outcomeLabel } from '../../utils/rmLabels'
const items=ref([]);const pagination=ref({});const page=ref(1);const error=ref('')
async function load(){try{const data=await rmApi.feedback({page:page.value,pageSize:20});items.value=data.items;pagination.value=data.pagination}catch(e){error.value=e.message}}
onMounted(load)
function friendlyAction(code) { return actionLabel(code) }
function friendlyOutcome(code) { return outcomeLabel(code) }
</script>
<template><div class="view-stack"><section class="section-block"><div class="section-heading"><div><h2>已完成沟通</h2><p>记录每次联系和客户回应，帮助后续建议越来越贴近实际。</p></div></div><div class="table-wrap"><table><thead><tr><th>时间</th><th>企业</th><th>业务</th><th>本次沟通</th><th>客户回应</th><th>进展</th><th>记录</th></tr></thead><tbody><tr v-for="item in items" :key="item.id"><td>{{item.created_at.slice(0,16).replace('T',' ')}}</td><td>{{item.enterprise_name}}</td><td>{{item.product_name}}</td><td>{{friendlyAction(item.action_code)}}</td><td>{{friendlyOutcome(item.outcome_code)}}</td><td><strong>{{Math.round(item.outcome_value*100)}} 分</strong></td><td>{{item.note||'—'}}</td></tr><tr v-if="!items.length"><td colspan="7" class="empty">尚未登记沟通记录</td></tr></tbody></table></div></section><Pagination v-if="pagination.total" :total="pagination.total" :page-size="pagination.pageSize" :current="pagination.page" @change="p=>{page=p;load()}"/><p v-if="error" class="error-banner">{{error}}</p></div></template>
