<script setup>
import { computed, onMounted, ref } from 'vue'
import { adminApi } from '../../api/admin'
import BusinessNodeGraph from '../../components/BusinessNodeGraph.vue'

const data = ref(null); const error = ref('')
const nodes = computed(() => (data.value?.nodes || []).map(node => ({ ...node, state: node.code === 'START' ? '起点' : '产品节点' })))
const edgeCount = computed(() => data.value?.edges.length || 0)
const productCount = computed(() => Math.max(0, (data.value?.nodes.length || 0) - 1))
const totalFlow = computed(() => (data.value?.edges || []).reduce((sum, edge) => sum + edge.count, 0))
onMounted(async () => { try { data.value = await adminApi.productFlow() } catch (e) { error.value = e.message } })
</script>
<template>
  <div v-if="data" class="view-stack">
    <section class="section-block">
      <div class="section-heading"><div><h2>完整产品业务节点图</h2><p>原点代表企业起点；圆点代表产品。同一横行保持平行，纵向列对齐。连线依据企业月度记录中先后新增的业务自动汇总。</p></div><span class="flow-summary">{{ productCount }} 个产品节点 · {{ edgeCount }} 条实际路径 · {{ totalFlow.toLocaleString() }} 次迁移</span></div>
      <BusinessNodeGraph :nodes="nodes" :edges="data.edges" full />
    </section>
    <section class="section-block">
      <div class="section-heading"><div><h2>路径明细</h2><p>用于核对图中的每一条连接关系，按出现次数从高到低排列。</p></div></div>
      <div class="table-wrap"><table><thead><tr><th>起点业务</th><th>目标业务</th><th>出现次数</th></tr></thead><tbody><tr v-for="edge in data.edges" :key="`${edge.from}-${edge.to}`"><td>{{ data.nodes.find(node => node.code === edge.from)?.name || '首次办理' }}</td><td>{{ data.nodes.find(node => node.code === edge.to)?.name }}</td><td><strong>{{ edge.count.toLocaleString() }}</strong></td></tr><tr v-if="!data.edges.length"><td colspan="3" class="empty">当前数据中还没有可统计的业务迁移</td></tr></tbody></table></div>
    </section>
  </div>
  <p v-else-if="error" class="error-banner">{{ error }}</p><div v-else class="loading">正在计算完整业务路径…</div>
</template>
