<script setup>
import { computed } from 'vue'

const props = defineProps({
  nodes: { type: Array, default: () => [] },
  edges: { type: Array, default: () => [] },
  full: { type: Boolean, default: false },
})

const columns = computed(() => props.full ? 4 : 3)
const positioned = computed(() => {
  const gapX = 250; const gapY = 86; const left = 72; const top = 44
  const current = props.nodes.filter(node => node.state === '已办理' || node.code === 'START')
  const suggested = props.nodes.filter(node => node.state !== '已办理' && node.code !== 'START')
  return props.nodes.map((node, index) => {
    let column; let row
    if (props.full) { column = index % columns.value; row = Math.floor(index / columns.value) }
    else if (current.some(item => item.code === node.code)) { column = 0; row = current.findIndex(item => item.code === node.code) }
    else { column = 2; row = suggested.findIndex(item => item.code === node.code) }
    return { ...node, x: left + column * gapX, y: top + row * gapY, column, row }
  })
})
const positions = computed(() => Object.fromEntries(positioned.value.map(node => [node.code, node])))
const width = computed(() => 72 + (columns.value - 1) * 250 + 210)
const height = computed(() => Math.max(150, 88 + (Math.max(0, ...positioned.value.map(node => node.row)) + 1) * 86))
function path(edge) {
  const from = positions.value[edge.from]; const to = positions.value[edge.to]
  if (!from || !to) return ''
  const middle = Math.round((from.x + to.x) / 2)
  return `M ${from.x} ${from.y} H ${middle} V ${to.y} H ${to.x}`
}
function edgeWeight(edge) { return Math.max(1.5, Math.min(5, 1.2 + Math.log10((edge.count || 1) + 1))) }
</script>

<template>
  <div class="business-node-map" :class="{ 'full-map': full }">
    <svg :viewBox="`0 0 ${width} ${height}`" role="img" aria-label="业务关系节点图">
      <g class="metro-guides"><line v-for="row in Math.max(1, ...positioned.map(node => node.row + 1))" :key="row" x1="42" :x2="width - 30" :y1="44 + (row - 1) * 86" :y2="44 + (row - 1) * 86"/></g>
      <g class="metro-edges"><path v-for="(edge,index) in edges" :key="`${edge.from}-${edge.to}-${index}`" :d="path(edge)" :stroke-width="edgeWeight(edge)"/></g>
      <g v-for="node in positioned" :key="node.code" class="metro-node" :class="{ suggested: node.state === '建议跟进', held: node.state !== '建议跟进' && node.code !== 'START', start: node.code === 'START' }">
        <circle :cx="node.x" :cy="node.y" r="10"/><circle class="node-core" :cx="node.x" :cy="node.y" r="4"/>
        <text :x="node.x + 17" :y="node.y - 3">{{ node.name }}</text>
        <text class="node-meta" :x="node.x + 17" :y="node.y + 14">{{ node.category }}<tspan v-if="node.rank"> · 建议 {{ node.rank }}</tspan></text>
        <title>{{ node.name }}{{ node.state ? `：${node.state}` : '' }}</title>
      </g>
    </svg>
  </div>
</template>
