<template>
  <!-- Phone bottom bar: Home, Budi, Search, Profile. Search opens the same
  command palette as the desktop top bar (every page and every Settings &
  Master Data list), so it also replaces the old Menu drawer. -->
  <nav
    class="fixed inset-x-0 bottom-0 z-30 flex items-stretch justify-around border-t bg-white pb-[env(safe-area-inset-bottom)] dark:border-gray-800 dark:bg-gray-900"
  >
    <router-link
      :to="{ name: 'Home' }"
      class="nav-item"
      :class="route.name === 'Home' && !anyOpen ? ACTIVE : IDLE"
    >
      <LucideIcon name="house" class="h-5 w-5" />
      Home
    </router-link>

    <button
      v-if="assistantConfigResource.data?.enabled"
      type="button"
      class="nav-item assistant-nav-item"
      :class="assistantState.visible ? ACTIVE : IDLE"
      @click="toggleAssistant"
    >
      <span class="assistant-nav-badge relative flex h-5 w-5 items-center justify-center">
        <AuditorIcon class="h-5 w-5" />
      </span>
      {{ botName }}
    </button>

    <button
      type="button"
      class="nav-item"
      :class="showCommandPalette ? ACTIVE : IDLE"
      @click="openCommandPalette"
    >
      <LucideIcon name="search" class="h-5 w-5" />
      Search
    </button>

    <button
      type="button"
      class="nav-item"
      :class="showProfile ? ACTIVE : IDLE"
      @click="showProfile = true"
    >
      <Avatar :image="avatarUrl" :label="userName" size="xs" class="!h-5 !w-5" />
      Profile
    </button>
  </nav>

  <!-- Profile sheet: slides up from the bottom. -->
  <Transition name="sheet-overlay">
    <div v-if="showProfile" class="fixed inset-0 z-40 bg-black/40" @click.self="showProfile = false">
      <Transition name="sheet" appear>
        <div
          v-if="showProfile"
          class="absolute inset-x-0 bottom-0 rounded-t-2xl bg-white px-4 pb-[calc(env(safe-area-inset-bottom)+1rem)] pt-2 shadow-2xl dark:bg-gray-900"
          role="dialog"
          aria-label="Profile"
        >
          <div class="mx-auto mb-3 h-1 w-10 rounded-full bg-gray-300 dark:bg-gray-700" />
          <div class="flex items-center gap-3 rounded-xl bg-gradient-to-br from-blue-50 to-white p-3 dark:from-gray-800 dark:to-gray-900">
            <Avatar :image="avatarUrl" :label="userName" size="2xl" class="flex-shrink-0 ring-2 ring-white dark:ring-gray-900" />
            <div class="min-w-0">
              <p class="sheet-name truncate text-gray-900 dark:text-gray-100">{{ userName }}</p>
              <p v-if="showEmail" class="truncate text-xs text-gray-500 dark:text-gray-400">{{ session.user }}</p>
              <span
                class="mt-1 inline-flex items-center gap-1 rounded-full px-1.5 py-px text-[0.6875rem] font-medium"
                :class="isAdmin ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300' : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-300'"
              >
                <LucideIcon :name="isAdmin ? 'shield' : 'user'" class="h-3 w-3" />
                {{ isAdmin ? 'Administrator access' : 'Finance user' }}
              </span>
            </div>
          </div>

          <ul class="mt-2 flex flex-col">
            <li v-for="item in profileItems" :key="item.label">
              <button
                type="button"
                class="flex w-full items-center gap-3 rounded-lg px-3 py-3 text-left text-sm transition-colors active:bg-gray-100 dark:active:bg-gray-800"
                :class="item.danger ? 'text-red-600 dark:text-red-400' : 'text-gray-800 dark:text-gray-200'"
                @click="run(item)"
              >
                <LucideIcon :name="item.icon" class="h-[1.125rem] w-[1.125rem]" />
                {{ item.label }}
              </button>
            </li>
          </ul>
        </div>
      </Transition>
    </div>
  </Transition>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Avatar } from 'frappe-ui'
import LucideIcon from '@/components/LucideIcon.vue'
import AuditorIcon from '@/components/AuditorIcon.vue'
import { assistantState, assistantConfigResource, toggleAssistant } from '@/data/aiAssistant'
import { showCommandPalette, openCommandPalette } from '@/data/commandPalette'
import { session, logoutResource } from '@/data/session'
import { clearFrontendCache } from '@/data/clearCache'
import { openProfileSettings } from '@/data/profileModal'
import { appConfigResource } from '@/data/appConfig'
import { useGravatarUrl } from '@/utils/gravatar'
import { flowAvailable, flowName, openFlow } from '@/data/flow'

const route = useRoute()
const showProfile = ref(false)

// Colours as Tailwind classes (dark mode included) rather than
// :global(.dark) rules in this scoped style block, which Vite's SFC
// compiler has mis-compiled before (see AppSidebar.vue).
const IDLE = 'text-gray-400 dark:text-gray-500'
const ACTIVE = 'font-semibold text-gray-900 dark:text-gray-100'

const botName = computed(() => assistantConfigResource.data?.bot_name || 'Budi')
const anyOpen = computed(() => assistantState.visible || showCommandPalette.value || showProfile.value)

const userName = computed(() => session.full_name || session.user || '')
const showEmail = computed(() => !!session.user && session.user !== userName.value)
const userEmail = computed(() => session.user)
const gravatarUrl = useGravatarUrl(userEmail)
const avatarUrl = computed(() => session.user_image || gravatarUrl.value)
const isAdmin = computed(() => !!appConfigResource.data?.can_manage_settings)

// Installed as an app (own window): Go to Desk would pull the window out
// of the app, so it's left out there.
const isStandalone =
  typeof window !== 'undefined' &&
  (window.matchMedia?.('(display-mode: standalone)').matches || window.navigator.standalone === true)

const profileItems = computed(() =>
  [
    { label: `${flowName.value} (Flow)`, icon: 'sparkles', onClick: openFlow, hidden: !flowAvailable.value },
    { label: 'Profile Settings', icon: 'user', onClick: openProfileSettings },
    { label: 'Go to Desk', icon: 'layout-grid', onClick: () => window.open('/app', '_self'), hidden: isStandalone },
    { label: 'Reload', icon: 'rotate-cw', onClick: () => window.location.reload() },
    { label: 'Clear Cache', icon: 'trash-2', onClick: clearFrontendCache },
    { label: 'Logout', icon: 'log-out', onClick: () => logoutResource.submit(), danger: true },
  ].filter((i) => !i.hidden),
)

function run(item) {
  showProfile.value = false
  item.onClick()
}

onMounted(() => {
  if (!appConfigResource.data && !appConfigResource.loading) appConfigResource.fetch()
})

// Navigating or opening the assistant / search closes the profile sheet.
watch(() => route.fullPath, () => {
  showProfile.value = false
})
watch(() => assistantState.visible, (open) => {
  if (open) showProfile.value = false
})
watch(showCommandPalette, (open) => {
  if (open) showProfile.value = false
})
</script>

<style scoped>
.nav-item {
  display: flex;
  flex: 1 1 0%;
  flex-direction: column;
  align-items: center;
  gap: 0.125rem;
  padding-top: 0.5rem;
  padding-bottom: 0.5rem;
  font-size: 0.75rem;
  transition: color 0.15s ease;
}

.sheet-name {
  font-size: 0.9375rem;
  font-weight: 600;
  line-height: 1.375rem;
}

.sheet-overlay-enter-active,
.sheet-overlay-leave-active {
  transition: opacity 0.2s ease;
}
.sheet-overlay-enter-from,
.sheet-overlay-leave-to {
  opacity: 0;
}
.sheet-enter-active,
.sheet-leave-active {
  transition: transform 0.25s cubic-bezier(0.22, 1, 0.36, 1);
}
.sheet-enter-from,
.sheet-leave-to {
  transform: translateY(100%);
}

/* Budi's icon breathes softly to invite a tap (not a hard blink, which
reads as an error). */
.assistant-nav-item .assistant-nav-badge {
  animation: assistant-nav-breathe 2.4s ease-in-out infinite;
}
.assistant-nav-badge::after {
  content: '';
  position: absolute;
  inset: -3px;
  border-radius: 9999px;
  border: 1.5px solid #6366f1;
  animation: assistant-nav-ping 2.4s ease-out infinite;
  pointer-events: none;
}
@keyframes assistant-nav-breathe {
  0%, 100% { transform: scale(1); }
  50% { transform: scale(1.12); }
}
@keyframes assistant-nav-ping {
  0% { opacity: 0.6; transform: scale(1); }
  100% { opacity: 0; transform: scale(1.5); }
}
@media (prefers-reduced-motion: reduce) {
  .assistant-nav-badge,
  .assistant-nav-badge::after,
  .sheet-enter-active,
  .sheet-leave-active {
    animation: none;
    transition: none;
  }
}
</style>
