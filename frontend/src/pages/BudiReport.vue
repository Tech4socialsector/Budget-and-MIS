<!--
  A report Budi built (budget_mis.ai.flow.create_report -> a "Budi Report" doc): a bar chart
  and a table of Budget vs Actual (or utilization %) per Unit, Operating Unit or head, year
  to date. Opened from the link in Budi's reply, or from /budi-reports.

  Only System Manager and Finance MIS Admin - the same roles Budi lets create one. The nav is
  not the check: budget_mis.api.budi_reports enforces the role itself, and computes the
  figures for whoever is VIEWING (a report holds only its definition, never numbers).

  Always full rupee numbers (never crores), and the table uses the same .fc-table colours
  as the other report tables (blue header, light-blue rows), so it reads as part of the app.
-->
<template>
  <AppLayout>
    <div class="flex flex-col gap-5">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 class="text-lg font-semibold text-gray-900 dark:text-gray-100">{{ report?.title || 'Budi report' }}</h1>
          <p v-if="report" class="mt-1 text-sm text-gray-500 dark:text-gray-400">
            {{ byLabel }} · {{ report.financial_year }} · year to date through {{ report.month }} · built by Budi for {{ report.created_by }}
          </p>
        </div>
        <Button variant="subtle" theme="gray" :loading="loading" @click="load">
          <template #prefix><FeatherIcon name="refresh-cw" class="h-4 w-4" /></template>
          Refresh
        </Button>
      </div>

      <ErrorMessage v-if="error" :message="error" />

      <div v-if="loading && !report" class="rounded-lg border border-gray-200 bg-white dark:border-gray-800 dark:bg-gray-900">
        <ReportSkeleton label="Loading report..." />
      </div>

      <div v-else-if="report && !report.rows.length" class="rounded-lg border border-gray-200 bg-white p-16 text-center text-sm text-gray-500 dark:border-gray-800 dark:bg-gray-900 dark:text-gray-400">
        No budget or actuals to show for this report. Check the names it covers, or whether you have access to those units.
      </div>

      <template v-else-if="report">
        <div class="rounded-lg border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
          <div :style="{ height: chartHeight + 'px' }">
            <canvas ref="canvasRef" />
          </div>
        </div>

        <div class="fc-scroll-wrapper">
          <table class="fc-table w-full min-w-[640px] text-sm">
            <thead>
              <tr class="fc-thead-main">
                <th class="fc-th text-left">{{ byLabel }}</th>
                <th class="fc-th text-right">Budget (₹)</th>
                <th class="fc-th text-right">Actual (₹)</th>
                <th class="fc-th text-right">Util %</th>
                <th class="fc-th text-right">Variance (₹)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="r in report.rows" :key="r.name" class="fc-row-sub">
                <td class="fc-td text-left font-medium">{{ r.name }}</td>
                <td class="fc-td text-right">{{ inr(r.budget_ytd) }}</td>
                <td class="fc-td text-right">{{ inr(r.actual_ytd) }}</td>
                <td class="fc-td text-right">{{ r.utilization_pct }}%</td>
                <td class="fc-td text-right" :class="r.budget_ytd - r.actual_ytd < 0 ? 'text-red-700 dark:text-red-400' : ''">
                  {{ inr(r.budget_ytd - r.actual_ytd) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="report.truncated" class="text-xs text-gray-500 dark:text-gray-400">Showing the largest 25 by budget.</p>
      </template>
    </div>
  </AppLayout>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Button, FeatherIcon, ErrorMessage } from 'frappe-ui'
import { Chart, BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend } from 'chart.js'
import AppLayout from '@/layouts/AppLayout.vue'
import ReportSkeleton from '@/components/ReportSkeleton.vue'
import { setPageTitle } from '@/data/pageTitle'
import { call } from '@/data/decrypt'
import { formatINR as inr } from '@/data/budgetTotals'

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend)

const props = defineProps({ name: { type: String, required: true } })

const report = ref(null)
const loading = ref(false)
const error = ref(null)
const canvasRef = ref(null)
let chart = null

const BY_LABELS = { unit: 'Unit', operating_unit: 'Operating Unit', head: 'Expense Head' }
const byLabel = computed(() => BY_LABELS[report.value?.by] || 'Name')
const chartHeight = computed(() => Math.max(280, (report.value?.rows.length || 0) * 38 + 80))

// The same blue / orange as the report tables' header and sub-header bands.
const BLUE = '#1e5fa8'
const ORANGE = '#e8792a'

async function load() {
  loading.value = true
  error.value = null
  try {
    const message = await call('budget_mis.api.budi_reports.get_report', { name: props.name })
    report.value = message
    setPageTitle(message.title)
    await nextTick()
    draw()
  } catch (e) {
    report.value = null
    error.value = e?.messages?.[0] || e?.message || 'Could not load this report. You may not have access to it.'
  } finally {
    loading.value = false
  }
}

function draw() {
  chart?.destroy()
  chart = null
  if (!canvasRef.value || !report.value?.rows.length) return
  const rows = report.value.rows
  const utilization = report.value.metric === 'utilization'
  const dark = document.documentElement.classList.contains('dark') || document.documentElement.dataset.theme === 'dark'
  const text = dark ? '#cbd5e1' : '#374151'
  const grid = dark ? 'rgba(226,232,240,0.12)' : 'rgba(21,42,67,0.08)'
  const datasets = utilization
    ? [{ label: 'Utilization %', data: rows.map((r) => r.utilization_pct), backgroundColor: BLUE }]
    : [
        { label: 'Budget', data: rows.map((r) => r.budget_ytd), backgroundColor: BLUE },
        { label: 'Actual', data: rows.map((r) => r.actual_ytd), backgroundColor: ORANGE },
      ]
  chart = new Chart(canvasRef.value, {
    type: 'bar',
    data: { labels: rows.map((r) => r.name.split(' (')[0]), datasets },
    options: {
      indexAxis: 'y',
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { labels: { color: text } },
        // full numbers in the tooltip too, never crores
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${utilization ? c.parsed.x + '%' : inr(c.parsed.x)}` } },
      },
      scales: {
        x: { ticks: { color: text, callback: (v) => (utilization ? v + '%' : inr(v)) }, grid: { color: grid } },
        y: { ticks: { color: text }, grid: { display: false } },
      },
    },
  })
}

onMounted(() => {
  setPageTitle('Budi report')
  load()
})
watch(() => props.name, load)
onBeforeUnmount(() => chart?.destroy())
</script>
