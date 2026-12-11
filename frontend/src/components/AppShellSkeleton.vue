<template>
  <!-- Shown by App.vue while the first navigation resolves, so the app never
  opens onto a blank white screen. Mirrors AppLayout's top bar + the Home (Explore) page. -->
  <div class="fixed inset-0 flex flex-col bg-surface-white" role="status" aria-busy="true" aria-label="Loading">
    <div class="flex h-12 flex-shrink-0 items-center gap-3 border-b border-outline-gray-1 px-5">
      <Skeleton width="2rem" height="2rem" class="!rounded-md" />
      <Skeleton width="7rem" height="0.875rem" />
      <div class="ml-auto flex items-center gap-3">
        <Skeleton width="1.75rem" height="1.75rem" class="!rounded-md" />
        <Skeleton width="1.75rem" height="1.75rem" class="!rounded-full" />
      </div>
    </div>
    <main class="flex flex-1 flex-col gap-4 overflow-hidden px-5 py-4 sm:px-6">
      <!-- Home (Explore): perspective switch and year, the number cards,
      then the table. -->
      <div class="flex items-center gap-3">
        <Skeleton width="24rem" height="2.5rem" class="!rounded-xl" />
        <Skeleton width="8rem" height="2.25rem" class="ml-auto !rounded-lg" />
      </div>
      <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Skeleton v-for="i in 4" :key="i" height="2.75rem" class="!rounded-xl" />
      </div>
      <div class="flex flex-col gap-2">
        <Skeleton v-for="i in 6" :key="i" height="2.5rem" />
      </div>
    </main>
  </div>
</template>

<script setup>
import Skeleton from '@/components/Skeleton.vue'
</script>
