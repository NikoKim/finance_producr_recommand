<script setup>
import { computed } from 'vue'

const props = defineProps({ title: String, unit: String, points: { type: Array, default: () => [] } })
const values = computed(() => props.points.map(point => Number(point.value)))
const max = computed(() => Math.max(0.01, ...values.value) * 1.12)
const coordinates = computed(() => props.points.map((point, index) => {
  const x = props.points.length === 1 ? 170 : 28 + index * (284 / (props.points.length - 1))
  const y = 122 - (Number(point.value) / max.value) * 96
  return { ...point, x, y }
}))
const polyline = computed(() => coordinates.value.map(point => `${point.x},${point.y}`).join(' '))
function display(value) { return Number(value).toFixed(4) }
</script>

<template>
  <figure class="metric-line-chart"><figcaption><strong>{{ title }}</strong><span>{{ unit }}</span></figcaption>
    <svg viewBox="0 0 340 156" role="img" :aria-label="title"><line class="chart-axis" x1="28" y1="122" x2="312" y2="122"/><line class="chart-axis" x1="28" y1="26" x2="28" y2="122"/><polyline :points="polyline" class="chart-line"/><g v-for="point in coordinates" :key="point.label"><circle :cx="point.x" :cy="point.y" r="4"/><text :x="point.x" :y="point.y - 9" text-anchor="middle">{{ display(point.value) }}</text><text :x="point.x" y="142" text-anchor="middle">{{ point.label }}</text></g></svg>
  </figure>
</template>
