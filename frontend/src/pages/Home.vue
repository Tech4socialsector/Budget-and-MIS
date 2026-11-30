<template>
  <AppLayout>
    <div class="flex flex-col gap-3">
      <!-- A soft tinted panel (not a dashed placeholder-style border) and a
      time-of-day greeting - small touches that make this read as a real
      landing page rather than an empty-state box waiting for content. -->
      <div class="rounded-xl bg-gradient-to-br from-blue-50 to-white px-5 py-3 dark:from-gray-800/60 dark:to-gray-900">
        <h2 class="text-base font-semibold text-gray-900 dark:text-gray-100">
          {{ greeting }}, {{ firstName }}
        </h2>
        <p class="mt-0.5 text-sm text-gray-600 dark:text-gray-400">Here is where your budget stands. Open a module to go deeper.</p>
      </div>

      <!-- Two columns: the module tiles (same size as always) on the left half,
      the budget & actuals overview (scoped to the user's own units) on the
      right half. Sized so the whole page fits a laptop/desktop screen
      without scrolling. On a phone the overview comes first, then the modules. -->
      <div class="grid items-start gap-6 lg:grid-cols-2 xl:gap-8">
        <nav aria-label="Modules" class="order-2 lg:order-1">
          <!-- Loading skeleton while the role-filtered modules load. -->
          <div v-if="modulesResource.loading && !modulesResource.data" class="grid grid-cols-1 gap-2 sm:grid-cols-2 min-[1600px]:grid-cols-3">
            <Skeleton v-for="i in 8" :key="'skel-' + i" width="100%" height="5.5rem" class="!rounded-2xl" />
          </div>
          <!-- Modules as wide list cards under section headings: the 4.5rem
          icon on the left, name and a one-line description on the right.
          Two per row, three on wide screens (so the page still fits
          without scrolling). A section with no modules is left out. -->
          <div v-else class="flex flex-col gap-3">
            <section v-for="group in homeCards" :key="group.key">
              <div class="mb-1.5 flex items-center gap-3">
                <h2 class="home-section-title flex-shrink-0 text-gray-500 dark:text-gray-400">{{ group.label }}</h2>
                <span class="h-px flex-1 bg-gray-200 dark:bg-gray-800" />
              </div>
              <div class="grid grid-cols-1 gap-2 sm:grid-cols-2 min-[1600px]:grid-cols-3">
                <button
                  v-for="tile in group.tiles"
                  :key="tile.key"
                  type="button"
                  class="group flex items-center gap-3.5 rounded-2xl border border-gray-200 bg-white p-2 pr-3 text-left shadow-sm transition-all duration-150 ease-out hover:-translate-y-0.5 hover:border-gray-300 hover:shadow-md active:translate-y-0 active:scale-[0.99] dark:border-gray-800 dark:bg-gray-900 dark:hover:border-gray-700"
                  @click="tile.onClick"
                >
                  <span class="flex h-16 w-16 flex-shrink-0 items-center justify-center rounded-xl bg-gray-50 ring-1 ring-gray-200 transition-colors duration-150 group-hover:bg-white dark:bg-gray-800 dark:ring-gray-700 sm:h-[4.5rem] sm:w-[4.5rem]">
                    <LucideIcon :name="tile.icon || 'layout-grid'" class="h-7 w-7 text-gray-600 transition-colors duration-150 group-hover:text-gray-900 dark:text-gray-300 dark:group-hover:text-gray-100 sm:h-8 sm:w-8" />
                  </span>
                  <span class="min-w-0 flex-1">
                    <span class="home-tile-name block text-gray-900 dark:text-gray-100">{{ tile.label }}</span>
                    <span v-if="MODULE_BLURBS[tile.name]" class="mt-0.5 line-clamp-2 block text-xs leading-snug text-gray-500 dark:text-gray-400">{{ MODULE_BLURBS[tile.name] }}</span>
                  </span>
                  <LucideIcon name="chevron-right" class="h-4 w-4 flex-shrink-0 text-gray-300 transition-all duration-150 group-hover:translate-x-0.5 group-hover:text-gray-500 dark:text-gray-600" />
                </button>
              </div>
            </section>
          </div>
        </nav>

        <div class="order-1 min-w-0 lg:order-2">
          <HomeOverview />
        </div>
      </div>

      <ErrorMessage v-if="modulesResource.error" :message="modulesResource.error" />
    </div>
  </AppLayout>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ErrorMessage } from 'frappe-ui'
import AppLayout from '@/layouts/AppLayout.vue'
import LucideIcon from '@/components/LucideIcon.vue'
import Skeleton from '@/components/Skeleton.vue'
import HomeOverview from '@/components/HomeOverview.vue'
import { session } from '@/data/session'
import { setPageTitle } from '@/data/pageTitle'
import { modulesResource, isSidebarModule } from '@/data/modules'

onMounted(() => {
  setPageTitle('Home')
  // The router guard's own ensureModulesLoaded() already fetches this on
  // first navigation into the app (including straight to /home) - calling
  // fetch() again here unconditionally could abort that still-in-flight
  // request (frappe-ui cancels a superseded call via AbortController), and
  // the resulting "signal is aborted without reason" rejection had no
  // .catch() to swallow it, so it landed in modulesResource.error and
  // rendered as a raw, user-visible error below the tiles. Skip the
  // redundant fetch whenever one is already loading or has already
  // resolved, and always catch (matching every other modulesResource.fetch()
  // call site in the app) so even a genuine abort never surfaces here.
  if (!modulesResource.data && !modulesResource.loading) {
    modulesResource.fetch().catch(() => {})
  }
})

const router = useRouter()

// First name only, not the full "Full Name" string - a greeting reads
// warmer addressing "Jerald" than "Jerald Smith", and session.user (an
// email/username) is the fallback only when full_name isn't set at all.
const firstName = computed(() => (session.full_name || session.user || '').split(' ')[0])

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
})

// Only a sidebar module (18-item Settings & Master Data: doctypes you
// manage, not reports you read) keeps the "one tile opens a sidebar full
// of items" shape - a sidebar makes sense for a settings area you move
// between record types within. Every other module is direct mode: its own
// single tile (Budget Summary, Budget vs Actual, Help & Support, ...)
// navigates straight to its Page/DocType or opens its URL, matching how a
// single report or external link is used: open it, read it, leave - not a
// list you browse within.
const homeTiles = computed(() => {
  const modules = modulesResource.data || []
  const tiles = []

  for (const mod of modules) {
    if (isSidebarModule(mod)) {
      tiles.push({
        key: 'mod-' + mod.label,
        name: mod.name,
        label: mod.label,
        icon: mod.icon,
        onClick: () => openItem(mod.doctypes?.[0]),
      })
      continue
    }

    if (!mod.direct) continue
    tiles.push({
      key: 'direct-' + mod.name,
      name: mod.name,
      label: mod.label,
      icon: mod.icon,
      onClick: () => openDirect(mod.direct, mod.label),
    })
  }

  return tiles
})

// Home sections: the tiles grouped the way people use them, keyed by App
// Module Setting name; within a section, tiles keep their own Sort Order.
// A module not listed here (a newly added tile) lands in "More" rather
// than disappearing.
const HOME_GROUPS = [
  { key: 'reports', label: 'Reports', modules: ['budget_dashboard', 'budget_summary', 'budget_vs_actual', 'mis_reports', 'foundation_consolidated'] },
  { key: 'budget', label: 'Budget Planning', modules: ['budget_import_template', 'budget_import_upload'] },
  { key: 'admin', label: 'Administration', modules: ['erp_actuals', 'combination_reconciliation', 'data_import', 'budget_master'] },
  { key: 'help', label: 'Help', modules: ['user_guide', 'help_support'] },
]

// One short line under each module's name on its Home card.
const MODULE_BLURBS = {
  budget_dashboard: 'Foundation-wide overview',
  budget_summary: 'Full budget, head to item',
  budget_vs_actual: 'Planned against actual spend',
  foundation_consolidated: 'Six consolidated views',
  mis_reports: 'Month-wise, year over year',
  budget_import_template: 'Download your template',
  budget_import_upload: 'Upload your filled budget',
  erp_actuals: 'Raw actuals from the ERP',
  data_import: 'Bulk-import records',
  combination_reconciliation: 'Find unmapped spending',
  budget_master: 'Units, cost centers and more',
  user_guide: 'How every page works',
  help_support: 'Raise a support ticket',
}

const homeCards = computed(() => {
  const tiles = homeTiles.value
  const grouped = new Set()
  const cards = HOME_GROUPS.map((group) => {
    const groupTiles = tiles.filter((tile) => group.modules.includes(tile.name))
    groupTiles.forEach((tile) => grouped.add(tile.key))
    return { ...group, tiles: groupTiles }
  })
  const rest = tiles.filter((tile) => !grouped.has(tile.key))
  if (rest.length) {
    cards.push({ key: 'more', label: 'More', tiles: rest })
  }
  return cards.filter((card) => card.tiles.length)
})

// A "SPA Page" item opens one of this app's built-in pages by its named
// route directly; a "DocType" item opens the generic DoctypeList route
// instead, keyed by its route slug param - mirrors AppSidebar.vue's own
// page_route/doctype_name branch for the same item shape. Deliberately does
// NOT call setActiveModule/clearActiveModule itself - router.js's own
// beforeEach already resolves the right module (or none, via
// isSidebarModule) for whichever route this lands on, the same way a
// direct URL visit or page refresh does, so this stays a single source of
// truth instead of two call sites that could disagree.
function openItem(item) {
  if (!item) return
  if (item.page_route) {
    router.push({ name: item.page_route })
  } else {
    router.push({ name: 'DoctypeList', params: { doctypeRoute: item.route } })
  }
}

// A direct-mode module's own destination (mod.direct) - one tile, one of
// three shapes depending on direct_item_type set in App Module Setting.
// tileLabel is the clicked tile's own label ("Dashboard") - passed through
// as a query param so the destination page can show that instead of its
// own default title when a role's tile has been redirected to a different
// page under the hood (DASHBOARD_REDIRECT_BY_ROLE in api/modules.py - e.g.
// Finance Unit Coordinator's "Dashboard" tile actually opens Budget vs
// Actual). A direct visit to that page's own URL/tile never carries this
// param, so it still shows its own real title in every other case.
function openDirect(direct, tileLabel) {
  if (direct.type === 'Page') {
    router.push({ name: direct.page_route, query: tileLabel ? { tileLabel } : undefined })
  } else if (direct.type === 'DocType') {
    router.push({ name: 'DoctypeList', params: { doctypeRoute: direct.route } })
  } else if (direct.type === 'URL') {
    window.open(direct.url, '_blank', 'noopener')
  }
}

</script>

<style scoped>
/* Small uppercase section label. A dedicated class because frappe-ui's
text-size utilities carry their own font weight. */
.home-section-title {
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.home-tile-name {
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.25rem;
}
</style>
