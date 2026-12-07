<template>
  <!-- Shown by App.vue while the first navigation resolves, so the app never
  opens onto a blank white screen. Mirrors AppLayout's top bar + Home page. -->
  <div class="fixed inset-0 flex flex-col bg-surface-white" role="status" aria-busy="true" aria-label="Loading">
    <div class="flex h-12 flex-shrink-0 items-center gap-3 border-b border-outline-gray-1 px-5">
      <Skeleton width="2rem" height="2rem" class="!rounded-md" />
      <Skeleton width="7rem" height="0.875rem" />
      <div class="ml-auto flex items-center gap-3">
        <Skeleton width="1.75rem" height="1.75rem" class="!rounded-md" />
        <Skeleton width="1.75rem" height="1.75rem" class="!rounded-full" />
      </div>
    </div>
    <main class="flex flex-1 flex-col gap-3 overflow-hidden px-5 py-4 sm:px-6">
      <Skeleton height="3.5rem" class="!rounded-xl" />
      <div class="grid items-start gap-6 lg:grid-cols-2 xl:gap-8">
        <ModuleTilesSkeleton />
        <div class="hidden flex-col gap-4 lg:flex">
          <div class="grid grid-cols-3 gap-3">
            <Skeleton v-for="i in 3" :key="i" height="4.5rem" />
          </div>
          <Skeleton height="14rem" />
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import Skeleton from '@/components/Skeleton.vue'
import ModuleTilesSkeleton from '@/components/ModuleTilesSkeleton.vue'
</script>
