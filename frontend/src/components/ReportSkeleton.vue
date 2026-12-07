<template>
  <div class="p-5" role="status" aria-busy="true" :aria-label="label || 'Loading'">
    <div v-if="label" class="mb-4 text-xs text-gray-500 dark:text-gray-400">{{ label }}</div>

    <!-- KPI cards row, for report pages that open with summary cards -->
    <div v-if="variant === 'cards' || variant === 'dashboard'" class="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
      <div v-for="i in 4" :key="'card-' + i" class="rounded-lg border border-gray-100 p-3 dark:border-gray-800">
        <Skeleton width="50%" height="0.625rem" />
        <Skeleton width="70%" height="1.5rem" class="mt-3" />
      </div>
    </div>

    <!-- Chart blocks, for the dashboard-style pages -->
    <div v-if="variant === 'dashboard'" class="mb-5 grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Skeleton v-for="i in 2" :key="'chart-' + i" height="14rem" />
    </div>

    <!-- Table: header row + body rows -->
    <div v-if="variant !== 'dashboard'" class="flex flex-col gap-2.5">
      <div class="grid gap-3" :style="gridStyle">
        <Skeleton v-for="c in cols" :key="'h-' + c" height="0.75rem" class="!bg-gray-200 dark:!bg-gray-700" />
      </div>
      <div v-for="r in rows" :key="'r-' + r" class="grid gap-3" :style="gridStyle">
        <Skeleton v-for="c in cols" :key="r + '-' + c" :width="c === 1 ? '85%' : '60%'" height="1rem" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import Skeleton from '@/components/Skeleton.vue'

const props = defineProps({
  // 'table' - header + rows; 'cards' - KPI cards above a table;
  // 'dashboard' - KPI cards above chart blocks.
  variant: { type: String, default: 'table' },
  rows: { type: Number, default: 8 },
  cols: { type: Number, default: 5 },
  // Optional caption, for waits long enough that people want to know what's
  // being worked on (e.g. "Building Summary in INR...").
  label: { type: String, default: '' },
})

const gridStyle = computed(() => ({ gridTemplateColumns: `repeat(${props.cols}, minmax(0, 1fr))` }))
</script>
