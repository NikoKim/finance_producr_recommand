<script setup>
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { computed } from 'vue'

const props = defineProps({ current: { type: Number, required: true }, pageSize: { type: Number, default: 20 }, total: { type: Number, required: true } })
const emit = defineEmits(['update:current', 'change'])
const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))
const pages = computed(() => {
  const visible = Math.min(7, pageCount.value)
  const start = Math.max(1, Math.min(props.current - 3, pageCount.value - visible + 1))
  return Array.from({ length: visible }, (_, index) => start + index)
})
function go(page) { if (page >= 1 && page <= pageCount.value && page !== props.current) { emit('update:current', page); emit('change', page) } }
</script>

<template><div v-if="total > pageSize" class="pagination"><span>共 {{ total }} 条</span><button class="icon-button" :disabled="current === 1" title="上一页" @click="go(current - 1)"><ChevronLeft :size="15" /></button><button v-for="page in pages" :key="page" class="page-number" :class="{ active: page === current }" @click="go(page)">{{ page }}</button><button class="icon-button" :disabled="current === pageCount" title="下一页" @click="go(current + 1)"><ChevronRight :size="15" /></button></div></template>
