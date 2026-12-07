<template>
  <div class="flex flex-col gap-3" role="status" aria-busy="true" aria-label="Loading modules">
    <section v-for="g in groups" :key="g">
      <div class="mb-1.5 flex items-center gap-3">
        <Skeleton width="4.5rem" height="0.625rem" />
        <span class="h-px flex-1 bg-gray-200 dark:bg-gray-800" />
      </div>
      <div class="grid grid-cols-1 gap-2 sm:grid-cols-2 min-[1600px]:grid-cols-3">
        <div
          v-for="i in tilesPerGroup"
          :key="g + '-' + i"
          class="flex items-center gap-3.5 rounded-2xl border border-gray-200 bg-white p-2 pr-3 shadow-sm dark:border-gray-800 dark:bg-gray-900"
        >
          <Skeleton width="4.5rem" height="4.5rem" class="!rounded-xl flex-shrink-0" />
          <div class="flex min-w-0 flex-1 flex-col gap-2">
            <Skeleton width="60%" height="0.875rem" />
            <Skeleton width="85%" height="0.625rem" />
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup>
import Skeleton from '@/components/Skeleton.vue'

defineProps({
  groups: { type: Number, default: 3 },
  tilesPerGroup: { type: Number, default: 2 },
})
</script>
