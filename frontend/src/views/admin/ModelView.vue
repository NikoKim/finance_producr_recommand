<script setup>
import { computed, onMounted, ref } from 'vue'
import { CheckCircle2, RefreshCw } from 'lucide-vue-next'
import { adminApi } from '../../api/admin'
import MetricLineChart from '../../components/MetricLineChart.vue'

const models = ref([]); const selected = ref(null); const message = ref(''); const error = ref(''); const busy = ref('')
const modelName = type => type === 'brec' ? '业务推荐模型' : '活动效果模型'
const bundleKey = model => model.config?.trainingJobId || `${model.created_at.slice(0, 16)}-${model.model_type === 'brec' ? 'series' : 'uplift'}`.replace(/-(series|uplift)$/, '')
const bundles = computed(() => {
  const map = new Map()
  for (const model of models.value) { const key = bundleKey(model); if (!map.has(key)) map.set(key, { key, createdAt: model.created_at, brec: null, uplift: null }); map.get(key)[model.model_type] = model }
  return [...map.values()].sort((a, b) => b.createdAt.localeCompare(a.createdAt))
})
async function load() { try { models.value = (await adminApi.models({ pageSize: 100 })).items } catch (e) { error.value = e.message } }
async function inspect(model) { try { selected.value = await adminApi.modelDetail(model.id) } catch (e) { error.value = e.message } }
async function activate(model) { busy.value = model.id; try { await adminApi.activateModel(model.id); message.value = `${modelName(model.model_type)}已切换为 ${model.version}`; await load(); if (selected.value?.id === model.id) await inspect(model) } catch (e) { error.value = e.message } finally { busy.value = '' } }
async function regenerate() { try { await adminApi.regenerate(); message.value = '全量推荐刷新任务已启动' } catch (e) { error.value = e.message } }
function metricValue(value) { return typeof value === 'number' && value < 1 ? value.toFixed(4) : value }
const metricLabels = {
  precisionAt1: '首条建议命中率', precisionAt3: '前三条建议命中率', recallAt3: '前三条建议覆盖率',
  ndcgAt3: '前三条排序质量', coverage: '业务覆盖率', validationLoss: '验证误差',
  rmse: '反馈预测偏差', averagePolicyUplift: '平均额外提升', observationCount: '历史记录数',
  treatmentCount: '沟通方式数', controlCount: '未联系对照数',
}
function metricLabel(key) { return metricLabels[key] || key }
onMounted(load)
</script>
<template><div class="view-stack"><div class="action-bar"><div><strong>模型版本与评估</strong><span>同一次训练产出的业务推荐模型和活动效果模型合并显示；可分别切换当前生效版本。</span></div><button class="secondary-button" @click="regenerate"><RefreshCw :size="16"/>刷新全量推荐</button></div><p v-if="message" class="success-banner">{{ message }}</p><p v-if="error" class="error-banner">{{ error }}</p>
  <section v-for="bundle in bundles" :key="bundle.key" class="model-bundle"><div class="bundle-heading"><strong>{{ bundle.createdAt.slice(0,16).replace('T',' ') }} 训练版本</strong><span>{{ bundle.key.startsWith('JOB-') ? bundle.key : '历史训练记录' }}</span></div><div class="model-pair"><article v-for="model in [bundle.brec,bundle.uplift].filter(Boolean)" :key="model.id" class="model-card" role="button" tabindex="0" @click="inspect(model)" @keyup.enter="inspect(model)"><div class="model-card-heading"><div><span>{{ modelName(model.model_type) }}</span><h2>{{ model.version }}</h2></div><b :class="model.status">{{ model.status === 'active' ? '当前生效' : '备用版本' }}</b></div><div class="model-card-metrics"><div v-for="(value,key) in model.metrics" :key="key" v-show="typeof value !== 'object'"><span>{{ metricLabel(key) }} <i v-if="model.status === 'active' && key === 'validationLoss'" class="metric-help" :title="'越低表示模型在验证数据上的误差越小。'">?</i></span><strong>{{ metricValue(value) }}</strong></div></div><div class="model-card-actions"><button class="text-button" @click.stop="inspect(model)">查看指标</button><button v-if="model.status !== 'active'" class="secondary-button compact" :disabled="busy === model.id" @click.stop="activate(model)">设为当前生效</button><span v-else class="active-model"><CheckCircle2 :size="15"/>当前生效</span></div></article></div></section>
  <section v-if="selected" class="section-block model-detail"><div class="section-heading"><div><h2>{{ modelName(selected.model_type) }}指标详情</h2><p>{{ selected.version }} · {{ selected.created_at.slice(0,16).replace('T',' ') }}</p></div><button class="icon-button" title="关闭指标详情" @click="selected=null">×</button></div><div class="metric-explanation-grid"><div v-for="(value,key) in selected.metrics" :key="key" v-show="typeof value !== 'object'" class="metric-explanation"><span>{{ metricLabel(key) }} <i v-if="selected.metricExplanations[key]" class="metric-help" :title="selected.metricExplanations[key]">?</i></span><strong>{{ metricValue(value) }}</strong><small>{{ selected.metricExplanations[key] || '本次训练保存的模型数据。' }}</small></div></div><div class="chart-grid"><MetricLineChart v-for="curve in selected.curves" :key="curve.key" v-bind="curve"/></div><p v-if="!selected.curves.length" class="empty">该历史版本未保存可绘制的逐轮指标；摘要指标仍可用于比较。</p></section>
  <div v-if="!models.length" class="empty">尚未训练模型，请先在“模型训练”中启动任务</div></div></template>
