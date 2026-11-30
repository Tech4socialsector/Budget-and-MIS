<template>
  <!-- Home overview: YTD budget against actuals for exactly the units this
  user may see. Everything on it comes from ONE call to the same scoped
  endpoint Budget vs Actual uses (get_combined_actuals_report with no unit -
  the server narrows it to get_allowed_units() on a direct call), so an
  admin sees the whole Foundation and everyone else only their own units. -->
  <div class="flex flex-col gap-3">
    <!-- Header: title, period picker, scope -->
    <div class="flex flex-wrap items-end justify-between gap-3">
      <div class="min-w-0">
        <h2 class="ov-title flex items-center gap-1.5 text-gray-900 dark:text-gray-100"><LucideIcon name="activity" class="h-[1.125rem] w-[1.125rem] text-blue-600 dark:text-blue-400" />Budget Pulse</h2>
        <p class="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-gray-500 dark:text-gray-400">
          <span>{{ fy ? `How your budget is tracking · April to ${month}, FY ${fy}` : 'How your budget is tracking' }}</span>
          <span
            v-if="scope"
            class="rounded-full px-2 py-0.5 font-medium"
            :class="scope.all ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300' : 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300'"
            :title="scope.title"
          >
            <LucideIcon :name="scope.all ? 'globe' : 'map-pin'" class="mr-0.5 inline h-3 w-3 align-[-2px]" />
            {{ scope.label }}
          </span>
        </p>
      </div>
    </div>

    <!-- No units assigned -->
    <div v-if="noAccess" class="rounded-2xl border border-dashed border-gray-300 p-8 text-center dark:border-gray-700">
      <LucideIcon name="lock" class="mx-auto h-8 w-8 text-gray-400" />
      <p class="mt-2 text-sm font-medium text-gray-800 dark:text-gray-200">No units are assigned to your account yet</p>
      <p class="mt-1 text-sm text-gray-500 dark:text-gray-400">Ask an admin to add your units in Finance User Access. The modules on the left are still available.</p>
    </div>

    <template v-else>
      <!-- KPI cards -->
      <!-- Compact: icon on the left, label and value beside it; the hint is
      a tooltip. Four in a row on a wide screen, two on a narrow one. -->
      <div class="grid grid-cols-2 gap-2 min-[1100px]:grid-cols-4">
        <div
          v-for="k in kpis"
          :key="k.key"
          class="flex items-center gap-2.5 rounded-xl border border-gray-200 bg-white px-3 py-2.5 shadow-sm dark:border-gray-800 dark:bg-gray-900"
          :title="k.hint"
        >
          <span class="flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg" :class="k.tint">
            <LucideIcon :name="k.icon" class="h-4 w-4" />
          </span>
          <div class="min-w-0 flex-1">
            <p class="truncate text-[0.6875rem] font-medium text-gray-500 dark:text-gray-400">{{ k.label }}</p>
            <Skeleton v-if="loading" width="5rem" height="1.125rem" class="mt-0.5" />
            <p v-else class="ov-kpi truncate" :class="k.valueClass || 'text-gray-900 dark:text-gray-100'">{{ k.value }}</p>
            <div v-if="k.bar !== undefined && !loading" class="mt-1 h-1 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
              <div class="h-full rounded-full transition-all duration-500" :style="{ width: Math.min(k.bar, 100) + '%', backgroundColor: utilizationColor(k.bar) }" />
            </div>
          </div>
        </div>
      </div>

      <p v-if="error" class="rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-200">
        The figures couldn't be loaded right now. Open Budget vs Actual for the full report.
      </p>

      <!-- By head + Needs attention -->
      <div class="grid gap-2.5 min-[1400px]:grid-cols-5">
        <section class="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900 min-[1400px]:col-span-3">
          <div class="flex items-center justify-between">
            <h3 class="ov-card-title text-gray-900 dark:text-gray-100">Spend vs plan, by expense head</h3>
            <div class="flex items-center gap-3 text-xs text-gray-500 dark:text-gray-400">
              <span class="flex items-center gap-1"><span class="h-2 w-2 rounded-sm bg-blue-200 dark:bg-blue-900" />Budget</span>
              <span class="flex items-center gap-1"><span class="h-2 w-2 rounded-sm bg-blue-600 dark:bg-blue-400" />Actual</span>
            </div>
          </div>
          <div v-if="loading" class="mt-4 flex flex-col gap-4">
            <Skeleton v-for="i in 3" :key="i" width="100%" height="2.25rem" />
          </div>
          <p v-else-if="!heads.length" class="mt-4 text-sm text-gray-500 dark:text-gray-400">No budget or spending recorded for this period.</p>
          <ul v-else class="mt-3 flex flex-col gap-3">
            <li v-for="h in heads" :key="h.name">
              <div class="flex items-baseline justify-between gap-2 text-sm">
                <span class="truncate font-medium text-gray-800 dark:text-gray-200">{{ h.label }}</span>
                <span class="flex-shrink-0 text-xs text-gray-500 dark:text-gray-400">
                  {{ fmtCr(h.actual) }} of {{ fmtCr(h.budget) }}
                  <span class="ml-1 font-semibold" :style="{ color: utilizationColor(h.pct) }">{{ h.pct }}%</span>
                </span>
              </div>
              <!-- Budget bar (light) with the actual bar (dark) on top,
              both scaled to the largest value among all heads. -->
              <div class="relative mt-1 h-2.5 rounded-full bg-gray-100 dark:bg-gray-800">
                <div class="absolute inset-y-0 left-0 rounded-full bg-blue-200 dark:bg-blue-900" :style="{ width: scaled(h.budget) + '%' }" />
                <div class="absolute inset-y-0 left-0 rounded-full bg-blue-600 transition-all duration-500 dark:bg-blue-400" :style="{ width: scaled(h.actual) + '%' }" />
              </div>
            </li>
          </ul>
        </section>

        <section class="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900 min-[1400px]:col-span-2">
          <h3 class="ov-card-title flex items-center gap-2 text-gray-900 dark:text-gray-100">
            <LucideIcon name="triangle-alert" class="h-4 w-4 text-red-500" />
            Watch list
          </h3>
          <p class="mt-0.5 text-xs text-gray-500 dark:text-gray-400">Areas that have gone past their budget</p>
          <div v-if="loading" class="mt-3 flex flex-col gap-2">
            <Skeleton v-for="i in 4" :key="i" width="100%" height="2.5rem" />
          </div>
          <div v-else-if="!overspent.length" class="mt-4 flex items-center gap-2 rounded-xl bg-green-50 p-3 text-sm text-green-800 dark:bg-green-900/30 dark:text-green-200">
            <LucideIcon name="circle-check" class="h-4 w-4 flex-shrink-0" />
            All clear - nothing is over budget.
          </div>
          <ul v-else class="mt-3 flex flex-col divide-y divide-gray-100 dark:divide-gray-800">
            <li v-for="o in overspent" :key="o.key" class="flex items-center justify-between gap-2 py-1.5">
              <div class="min-w-0">
                <p class="truncate text-sm text-gray-800 dark:text-gray-200">{{ o.label }}</p>
                <p class="truncate text-xs text-gray-500 dark:text-gray-400">{{ o.head }}</p>
              </div>
              <div class="flex-shrink-0 text-right">
                <p class="text-sm font-semibold text-red-600 dark:text-red-400">{{ o.pct }}%</p>
                <p class="text-xs text-gray-500 dark:text-gray-400">+{{ fmtCr(o.actual - o.budget) }}</p>
              </div>
            </li>
          </ul>
        </section>
      </div>

      <!-- Top spending areas -->
      <section class="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900">
        <div class="flex items-center justify-between gap-2">
          <h3 class="ov-card-title text-gray-900 dark:text-gray-100">Where the money is going</h3>
          <button
            type="button"
            class="flex items-center gap-1 text-sm font-medium text-blue-600 hover:text-blue-700 dark:text-blue-400"
            @click="router.push({ name: 'BudgetVsActual' })"
          >
            See full report <LucideIcon name="arrow-right" class="h-4 w-4" />
          </button>
        </div>
        <div v-if="loading" class="mt-3 flex flex-col gap-2">
          <Skeleton v-for="i in 5" :key="i" width="100%" height="2rem" />
        </div>
        <p v-else-if="!topAreas.length" class="mt-3 text-sm text-gray-500 dark:text-gray-400">No spending recorded for this period.</p>
        <div v-else class="mt-3 overflow-x-auto">
          <table class="w-full min-w-[34rem] text-sm">
            <thead>
              <tr class="text-left text-xs text-gray-500 dark:text-gray-400">
                <th class="pb-2 font-medium">Area</th>
                <th class="pb-2 text-right font-medium">Budget</th>
                <th class="pb-2 text-right font-medium">Actual</th>
                <th class="w-40 pb-2 pl-4 font-medium">Used</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100 dark:divide-gray-800">
              <tr v-for="a in topAreas" :key="a.key">
                <td class="py-1.5 pr-2">
                  <p class="text-gray-800 dark:text-gray-200">{{ a.label }}</p>
                  <p class="text-xs text-gray-500 dark:text-gray-400">{{ a.head }}</p>
                </td>
                <td class="py-1.5 text-right text-gray-700 dark:text-gray-300">{{ fmtCr(a.budget) }}</td>
                <td class="py-1.5 text-right font-medium text-gray-900 dark:text-gray-100">{{ fmtCr(a.actual) }}</td>
                <td class="py-1.5 pl-4">
                  <div class="flex items-center gap-2">
                    <div class="h-1.5 flex-1 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800">
                      <div class="h-full rounded-full" :style="{ width: Math.min(a.pct, 100) + '%', backgroundColor: utilizationColor(a.pct) }" />
                    </div>
                    <span class="w-10 text-right text-xs font-semibold" :style="{ color: utilizationColor(a.pct) }">{{ a.pct }}%</span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import LucideIcon from '@/components/LucideIcon.vue'
import Skeleton from '@/components/Skeleton.vue'
import { call } from '@/data/decrypt'
import { MONTHS } from '@/data/monthlyMisData'
import { nodeActual, nodeBudget, treeTotal, utilizationColor } from '@/data/dashboardData'

const router = useRouter()

const loading = ref(true)
const error = ref(false)
const noAccess = ref(false)
const tree = ref([])
const scope = ref(null)
const fy = ref('')
const month = ref('')

// Crores with two decimals (₹1,234.56 Cr) - finer than formatCr's whole
// crores, since one unit's figures are often under ₹100 Cr.
function fmtCr(n) {
  return '₹' + new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format((n || 0) / 1e7) + ' Cr'
}

function pct(actual, budget) {
  return budget > 0 ? Math.round((actual / budget) * 100) : 0
}

// ERP names come with doubled spaces and often in capitals ("CAPITAL  EXPENSES").
function niceName(name) {
  const clean = String(name || '').replace(/\s+/g, ' ').trim()
  return clean === clean.toUpperCase() ? clean.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase()) : clean
}

const totals = computed(() => {
  const budget = tree.value.reduce((s, h) => s + treeTotal(h, nodeBudget), 0)
  const actual = tree.value.reduce((s, h) => s + treeTotal(h, nodeActual), 0)
  return { budget, actual, pct: pct(actual, budget) }
})

const kpis = computed(() => {
  const t = totals.value
  const left = t.budget - t.actual
  return [
    { key: 'budget', label: 'Planned so far', icon: 'wallet', tint: 'bg-blue-50 text-blue-600 dark:bg-blue-900/40 dark:text-blue-300', value: fmtCr(t.budget), hint: `FY ${fy.value}, up to ${month.value}` },
    { key: 'actual', label: 'Spent so far', icon: 'receipt', tint: 'bg-violet-50 text-violet-600 dark:bg-violet-900/40 dark:text-violet-300', value: fmtCr(t.actual), hint: 'From the ERP' },
    { key: 'util', label: 'Budget used', icon: 'gauge', tint: 'bg-amber-50 text-amber-600 dark:bg-amber-900/40 dark:text-amber-300', value: `${t.pct}%`, bar: t.pct, valueClass: '', hint: t.pct > 100 ? 'Over budget' : t.pct >= 60 ? 'On track' : 'Below 60% of budget' },
    left >= 0
      ? { key: 'left', label: 'Still available', icon: 'piggy-bank', tint: 'bg-green-50 text-green-600 dark:bg-green-900/40 dark:text-green-300', value: fmtCr(left), hint: 'Budget not yet spent' }
      : { key: 'left', label: 'Overspent by', icon: 'triangle-alert', tint: 'bg-red-50 text-red-600 dark:bg-red-900/40 dark:text-red-300', value: fmtCr(-left), valueClass: 'text-red-600 dark:text-red-400', hint: 'Spent beyond the budget' },
  ]
})

const heads = computed(() =>
  tree.value
    .map((h) => {
      const budget = treeTotal(h, nodeBudget)
      const actual = treeTotal(h, nodeActual)
      return { name: h.name, label: niceName(h.name), budget, actual, pct: pct(actual, budget) }
    })
    .filter((h) => h.budget || h.actual),
)

const maxHead = computed(() => Math.max(1, ...heads.value.map((h) => Math.max(h.budget, h.actual))))
function scaled(v) {
  return Math.max(0, (v / maxHead.value) * 100)
}

// Every sub-head (one level under a head), with its head's name.
const subHeads = computed(() => {
  const list = []
  for (const h of tree.value) {
    for (const s of h.sub_heads || []) {
      const budget = treeTotal(s, nodeBudget)
      const actual = treeTotal(s, nodeActual)
      if (!budget && !actual) continue
      list.push({ key: `${h.name}/${s.name}`, label: niceName(s.name), head: niceName(h.name), budget, actual, pct: pct(actual, budget) })
    }
  }
  return list
})

const topAreas = computed(() => [...subHeads.value].sort((a, b) => b.actual - a.actual).slice(0, 5))

// Over budget: spent more than budgeted (and something was budgeted).
const overspent = computed(() =>
  subHeads.value
    .filter((s) => s.budget > 0 && s.actual > s.budget)
    .sort((a, b) => b.actual - b.budget - (a.actual - a.budget))
    
    .slice(0, 4),
)

// Same default as Monthly MIS: the current financial year (if listed)
// and the previous, completed month.
function defaultPeriod(years) {
  const now = new Date()
  const y = now.getFullYear()
  const m = now.getMonth() + 1
  const curFY = (m >= 4 ? y : y - 1) + '-' + String(m >= 4 ? y + 1 : y).slice(-2)
  const year = years.includes(curFY) ? curFY : years[0]
  const prevM = m === 1 ? 12 : m - 1
  const name = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][prevM - 1]
  return { year, month: MONTHS.includes(name) ? name : 'March' }
}

let requestId = 0
async function load() {
  if (!fy.value || !month.value) return
  const id = ++requestId
  loading.value = true
  error.value = false
  try {
    // No unit passed: the server scopes this to the caller's own units.
    const result = await call('budget_mis.api.budget_vs_actual.get_combined_actuals_report', {
      financial_year: fy.value,
      month: month.value,
    })
    if (id !== requestId) return
    tree.value = Array.isArray(result) ? result : []
  } catch {
    if (id !== requestId) return
    tree.value = []
    error.value = true
  } finally {
    if (id === requestId) loading.value = false
  }
}

watch([fy, month], load)

onMounted(async () => {
  try {
    const [yearRows, units] = await Promise.all([
      call('budget_mis.api.filter_options.get_financial_year_list'),
      call('budget_mis.api.filter_options.get_units'),
    ])
    const unitNames = (units?.data || []).map((u) => u.value).filter(Boolean)
    if (units?.restricted) {
      if (!unitNames.length) {
        noAccess.value = true
        loading.value = false
        return
      }
      scope.value = {
        all: false,
        label: unitNames.length <= 3 ? `Your units: ${unitNames.join(', ')}` : `Your ${unitNames.length} units`,
        title: unitNames.join(', '),
      }
    } else {
      scope.value = { all: true, label: 'All units', title: 'You can see every unit' }
    }
    const years = (yearRows || []).map((r) => r.financial_year).filter(Boolean)
    if (!years.length) {
      error.value = true
      loading.value = false
      return
    }
    const d = defaultPeriod(years)
    month.value = d.month
    fy.value = d.year // the watcher loads the figures
  } catch {
    error.value = true
    loading.value = false
  }
})
</script>

<style scoped>
/* Dedicated classes: frappe-ui's text-size utilities carry their own
font weight, which would win over a plain font-* utility. */
.ov-title {
  font-size: 1.0625rem;
  font-weight: 600;
  line-height: 1.5rem;
}
.ov-card-title {
  font-size: 0.9375rem;
  font-weight: 600;
  line-height: 1.375rem;
}
.ov-kpi {
  font-size: 1rem;
  font-weight: 700;
  line-height: 1.375rem;
  letter-spacing: -0.01em;
}
</style>
