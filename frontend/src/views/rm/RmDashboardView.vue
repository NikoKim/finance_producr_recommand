<script setup>
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ArrowRight, Building2, Plus, Sparkles, Target } from 'lucide-vue-next'
import { rmApi } from '../../api/rm'
import { actionLabel } from '../../utils/rmLabels'

const data = ref(null); const error = ref('')
async function load() { try { data.value = await rmApi.dashboard() } catch (e) { error.value = e.message } }
function friendlyAction(value) { return actionLabel(value) }
onMounted(load)
</script>
<template><div v-if="data" class="view-stack">
  <div class="action-bar"><div><strong>{{ data.businessDate }}</strong><span>近期值得联系的企业和业务已按经营情况整理</span></div><RouterLink class="primary-button" to="/rm/enterprises/new"><Plus :size="17" />新增企业</RouterLink></div>
  <section class="metric-grid"><div class="metric"><Building2/><span>负责企业</span><strong>{{ data.enterpriseCount.toLocaleString() }}</strong></div><div class="metric"><Target/><span>待经营机会</span><strong>{{ data.openOpportunityCount.toLocaleString() }}</strong></div><div class="metric"><Sparkles/><span>高潜企业</span><strong>{{ data.highPotentialCount.toLocaleString() }}</strong></div><div class="metric stage-metric"><span>生命周期分布</span><div class="stage-inline"><b v-for="(count,name) in data.lifecycleDistribution" :key="name">{{ name }} {{ count }}</b></div></div></section>
  <section class="section-block"><div class="section-heading"><div><h2>优先经营机会</h2><p>结合企业近况、同类企业经验、办理条件和过往沟通结果整理</p></div><RouterLink to="/rm/opportunities" class="text-link">查看全部<ArrowRight :size="15" /></RouterLink></div>
    <div class="table-wrap"><table><thead><tr><th>企业</th><th>发展阶段</th><th>建议业务</th><th>优先程度</th><th>建议先做什么</th><th>预计提升</th><th>状态</th></tr></thead><tbody><tr v-for="item in data.topOpportunities" :key="item.id"><td><RouterLink :to="`/rm/enterprises/${item.enterprise_id}`">{{ item.enterprise_name }}</RouterLink></td><td><span class="badge">{{ item.lifecycle_stage }}</span></td><td>{{ item.product_name }}</td><td><strong>{{ Math.round(item.final_score*100) }}%</strong></td><td>{{ friendlyAction(item.recommended_action) }}</td><td class="positive">+{{ (item.uplift_score*100).toFixed(1) }} 分</td><td>{{ item.status }}</td></tr></tbody></table></div>
  </section>
</div><p v-else-if="error" class="error-banner">{{ error }}</p><div v-else class="loading">正在加载经营数据…</div></template>
