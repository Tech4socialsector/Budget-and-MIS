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
				<h2 class="ov-title flex items-center gap-1.5 text-gray-900 dark:text-gray-100">
					<span
						class="ov-beat relative flex h-6 w-6 items-center justify-center rounded-full bg-red-50 dark:bg-red-900/40"
						><LucideIcon
							name="heart-pulse"
							class="h-[1.0625rem] w-[1.0625rem] text-red-500 dark:text-red-400" /></span
					>Budget Pulse
					<!-- Budget health at a glance: a heart and a one-word status from
          how much of the budget is used so far. -->
					<span
						v-if="!loading && !noAccess && !error && totals.budget > 0"
						class="ov-rise ml-1 inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium"
						:class="health.chip"
						:title="health.title"
					>
						<LucideIcon name="heart" class="ov-heart h-3 w-3" :class="health.heart" />
						{{ health.label }}
					</span>
				</h2>
				<p
					class="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-gray-600 dark:text-gray-300"
				>
					<span>{{
						fy
							? `How your budget is tracking · April to ${month}, FY ${fy}`
							: "How your budget is tracking"
					}}</span>
					<span
						v-if="scope"
						class="rounded-full px-2 py-0.5 font-medium"
						:class="
							scope.all
								? 'bg-blue-50 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300'
								: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300'
						"
						:title="scope.title"
					>
						<LucideIcon
							:name="scope.all ? 'globe' : 'map-pin'"
							class="mr-0.5 inline h-3 w-3 align-[-2px]"
						/>
						{{ scope.label }}
					</span>
				</p>
			</div>
			<!-- Amounts as ₹ Cr (default) or in full rupees. Remembered in this
      browser only, so it is a display preference, never a data change. -->
			<button
				type="button"
				role="switch"
				:aria-checked="showFull"
				class="ov-switch group inline-flex flex-shrink-0 items-center gap-2 rounded-full py-1 pl-2.5 pr-1.5 text-xs font-medium text-gray-600 transition-colors duration-150 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800"
				title="Show amounts in full rupees instead of crores"
				@click="showFull = !showFull"
			>
				Full amounts
				<span
					class="relative h-4 w-7 rounded-full transition-colors duration-200"
					:class="showFull ? 'bg-blue-600' : 'bg-gray-300 dark:bg-gray-600'"
				>
					<span
						class="absolute left-0.5 top-0.5 h-3 w-3 rounded-full bg-white shadow transition-transform duration-200"
						:class="showFull ? 'translate-x-3' : ''"
					/>
				</span>
			</button>
		</div>

		<!-- No units assigned -->
		<div
			v-if="noAccess"
			class="rounded-2xl border border-dashed border-gray-300 p-8 text-center dark:border-gray-700"
		>
			<LucideIcon name="lock" class="mx-auto h-8 w-8 text-gray-400" />
			<p class="mt-2 text-sm font-medium text-gray-800 dark:text-gray-200">
				No units are assigned to your account yet
			</p>
			<p class="mt-1 text-sm text-gray-600 dark:text-gray-300">
				Ask an admin to add your units in Finance User Access. The modules on the left are
				still available.
			</p>
		</div>

		<template v-else>
			<!-- KPI cards -->
			<!-- Compact: icon on the left, label and value beside it; the hint is
      a tooltip. Four in a row on a wide screen, two on a narrow one. -->
			<div class="grid grid-cols-2 gap-2 min-[1100px]:grid-cols-4">
				<div
					v-for="(k, i) in kpis"
					:key="k.key"
					class="ov-rise flex items-center gap-2.5 rounded-xl border border-gray-200 bg-white px-3 py-2.5 shadow-sm transition-all duration-200 hover:-translate-y-0.5 hover:shadow-md dark:border-gray-800 dark:bg-gray-900"
					:style="{ animationDelay: i * 70 + 'ms' }"
					:title="k.hint"
				>
					<span
						class="ov-icon-pop flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg"
						:class="k.tint"
						:style="{ animationDelay: 150 + i * 70 + 'ms' }"
					>
						<LucideIcon :name="k.icon" class="h-4 w-4" />
					</span>
					<div class="min-w-0 flex-1">
						<p class="truncate text-xs font-medium text-gray-600 dark:text-gray-300">
							{{ k.label }}
						</p>
						<Skeleton v-if="loading" width="5rem" height="1.125rem" class="mt-0.5" />
						<p
							v-else
							class="ov-kpi tabular-nums"
							:class="[
								showFull ? 'ov-kpi-full' : 'truncate',
								k.valueClass || 'text-gray-900 dark:text-gray-100',
							]"
						>
							{{ k.value }}
						</p>
						<div
							v-if="k.bar !== undefined && !loading"
							class="mt-1 h-1 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800"
						>
							<div
								class="h-full rounded-full"
								:style="{
									width: Math.min(k.bar, 100) * progress + '%',
									backgroundColor: utilizationColor(k.bar),
								}"
							/>
						</div>
					</div>
				</div>
			</div>

			<p
				v-if="error"
				class="rounded-xl bg-amber-50 p-3 text-sm text-amber-800 dark:bg-amber-900/30 dark:text-amber-200"
			>
				The figures couldn't be loaded right now. Open Budget vs Actual for the full
				report.
			</p>

			<!-- By head + Needs attention -->
			<div class="grid gap-2.5 min-[1400px]:grid-cols-5">
				<section
					class="ov-rise rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900 min-[1400px]:col-span-3"
					style="animation-delay: 280ms"
				>
					<div class="flex items-center justify-between">
						<h3 class="ov-card-title text-gray-900 dark:text-gray-100">
							Spend vs plan, by expense head
						</h3>
						<div
							class="flex items-center gap-3 text-xs text-gray-600 dark:text-gray-300"
						>
							<span class="flex items-center gap-1"
								><span
									class="h-2 w-2 rounded-sm bg-blue-200 dark:bg-blue-900"
								/>Budget</span
							>
							<span class="flex items-center gap-1"
								><span
									class="h-2 w-2 rounded-sm bg-blue-600 dark:bg-blue-400"
								/>Actual</span
							>
						</div>
					</div>
					<div v-if="loading" class="mt-4 flex flex-col gap-4">
						<Skeleton v-for="i in 3" :key="i" width="100%" height="2.25rem" />
					</div>
					<p
						v-else-if="!heads.length"
						class="mt-4 text-sm text-gray-600 dark:text-gray-300"
					>
						No budget or spending recorded for this period.
					</p>
					<ul v-else class="mt-3 flex flex-col gap-3">
						<li v-for="h in heads" :key="h.name">
							<div class="flex items-baseline justify-between gap-2 text-sm">
								<span
									class="truncate font-medium text-gray-800 dark:text-gray-200"
									>{{ h.label }}</span
								>
								<span
									class="flex-shrink-0 text-xs text-gray-600 dark:text-gray-300"
								>
									{{ fmtCr(h.actual) }} of {{ fmtCr(h.budget) }}
									<span
										class="ml-1 font-semibold tabular-nums"
										:style="{ color: utilizationColor(h.pct) }"
										>{{ Math.round(h.pct * progress) }}%</span
									>
								</span>
							</div>
							<!-- Budget bar (light) with the actual bar (dark) on top,
              both scaled to the largest value among all heads. -->
							<div
								class="relative mt-1 h-2.5 rounded-full bg-gray-100 dark:bg-gray-800"
							>
								<div
									class="absolute inset-y-0 left-0 rounded-full bg-blue-200 dark:bg-blue-900"
									:style="{ width: scaled(h.budget) * progress + '%' }"
								/>
								<div
									class="absolute inset-y-0 left-0 rounded-full bg-blue-600 dark:bg-blue-400"
									:style="{ width: scaled(h.actual) * progressLate + '%' }"
								/>
							</div>
						</li>
					</ul>
				</section>

				<section
					class="ov-rise rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900 min-[1400px]:col-span-2"
					style="animation-delay: 350ms"
				>
					<h3
						class="ov-card-title flex items-center gap-2 text-gray-900 dark:text-gray-100"
					>
						<LucideIcon name="triangle-alert" class="h-4 w-4 text-red-500" />
						Watch list
					</h3>
					<p class="mt-0.5 text-xs text-gray-600 dark:text-gray-300">
						Areas that have gone past their budget
					</p>
					<div v-if="loading" class="mt-3 flex flex-col gap-2">
						<Skeleton v-for="i in 4" :key="i" width="100%" height="2.5rem" />
					</div>
					<div
						v-else-if="!overspent.length"
						class="mt-4 flex items-center gap-2 rounded-xl bg-green-50 p-3 text-sm text-green-800 dark:bg-green-900/30 dark:text-green-200"
					>
						<LucideIcon name="circle-check" class="h-4 w-4 flex-shrink-0" />
						All clear - nothing is over budget.
					</div>
					<ul
						v-else
						class="mt-3 flex flex-col divide-y divide-gray-100 dark:divide-gray-800"
					>
						<li
							v-for="(o, i) in overspent"
							:key="o.key"
							class="ov-slide flex items-center justify-between gap-2 py-1.5"
							:style="{ animationDelay: 500 + i * 80 + 'ms' }"
						>
							<div class="min-w-0">
								<p class="truncate text-sm text-gray-800 dark:text-gray-200">
									{{ o.label }}
								</p>
								<p class="truncate text-xs text-gray-600 dark:text-gray-300">
									{{ o.head }}
								</p>
							</div>
							<div class="flex-shrink-0 text-right">
								<p
									class="ov-alert text-sm font-semibold text-red-600 dark:text-red-400"
								>
									{{ o.pct }}%
								</p>
								<p class="text-xs text-gray-600 dark:text-gray-300">
									+{{ fmtCr(o.actual - o.budget) }}
								</p>
							</div>
						</li>
					</ul>
				</section>
			</div>

			<!-- Top spending areas -->
			<section
				class="ov-rise rounded-2xl border border-gray-200 bg-white p-4 shadow-sm dark:border-gray-800 dark:bg-gray-900"
				style="animation-delay: 420ms"
			>
				<div class="flex items-center justify-between gap-2">
					<h3 class="ov-card-title text-gray-900 dark:text-gray-100">
						Where the money is going
					</h3>
					<button
						type="button"
						class="flex items-center gap-1 text-sm font-medium text-blue-600 hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
						@click="router.push({ name: 'BudgetVsActual' })"
					>
						See full report <LucideIcon name="arrow-right" class="h-4 w-4" />
					</button>
				</div>
				<div v-if="loading" class="mt-3 flex flex-col gap-2">
					<Skeleton v-for="i in 5" :key="i" width="100%" height="2rem" />
				</div>
				<p
					v-else-if="!topAreas.length"
					class="mt-3 text-sm text-gray-600 dark:text-gray-300"
				>
					No spending recorded for this period.
				</p>
				<div v-else class="mt-3 overflow-x-auto">
					<table class="w-full min-w-[34rem] text-sm">
						<thead>
							<tr class="text-left text-xs text-gray-600 dark:text-gray-300">
								<th class="pb-2 font-medium">Area</th>
								<th class="pb-2 text-right font-medium">Budget</th>
								<th class="pb-2 text-right font-medium">Actual</th>
								<th class="w-40 pb-2 pl-4 font-medium">Used</th>
							</tr>
						</thead>
						<tbody class="divide-y divide-gray-100 dark:divide-gray-800">
							<tr
								v-for="(a, i) in topAreas"
								:key="a.key"
								class="ov-slide"
								:style="{ animationDelay: 550 + i * 70 + 'ms' }"
							>
								<td class="py-1.5 pr-2">
									<p class="text-gray-800 dark:text-gray-200">{{ a.label }}</p>
									<p class="text-xs text-gray-600 dark:text-gray-300">
										{{ a.head }}
									</p>
								</td>
								<td class="py-1.5 text-right text-gray-700 dark:text-gray-300">
									{{ fmtCr(a.budget) }}
								</td>
								<td
									class="py-1.5 text-right font-medium text-gray-900 dark:text-gray-100"
								>
									{{ fmtCr(a.actual) }}
								</td>
								<td class="py-1.5 pl-4">
									<div class="flex items-center gap-2">
										<div
											class="h-1.5 flex-1 overflow-hidden rounded-full bg-gray-100 dark:bg-gray-800"
										>
											<div
												class="h-full rounded-full"
												:style="{
													width:
														Math.min(a.pct, 100) * progressLate + '%',
													backgroundColor: utilizationColor(a.pct),
												}"
											/>
										</div>
										<span
											class="w-10 text-right text-xs font-semibold tabular-nums"
											:style="{ color: utilizationColor(a.pct) }"
											>{{ Math.round(a.pct * progressLate) }}%</span
										>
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
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import LucideIcon from "@/components/LucideIcon.vue";
import Skeleton from "@/components/Skeleton.vue";
import { call } from "@/data/decrypt";
import { MONTHS } from "@/data/monthlyMisData";
import { nodeActual, nodeBudget, treeTotal, utilizationColor } from "@/data/dashboardData";

const router = useRouter();

const loading = ref(true);
const error = ref(false);
const noAccess = ref(false);
const tree = ref([]);
const scope = ref(null);
const fy = ref("");
const month = ref("");

// Display preference: full rupees instead of crores. Per browser; storage can
// be blocked, in which case it simply doesn't persist.
const SHOW_FULL_KEY = "budget-mis:overview-full-amounts";
function readShowFull() {
	try {
		return localStorage.getItem(SHOW_FULL_KEY) === "1";
	} catch {
		return false;
	}
}
const showFull = ref(readShowFull());
watch(showFull, (v) => {
	try {
		localStorage.setItem(SHOW_FULL_KEY, v ? "1" : "0");
	} catch {
		/* not remembered: fine */
	}
});

// Crores with two decimals (₹1,234.56 Cr) - finer than formatCr's whole
// crores, since one unit's figures are often under ₹100 Cr.
function fmtCr(n) {
	if (showFull.value)
		return (
			"₹" +
			new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.round(n || 0))
		);
	return (
		"₹" +
		new Intl.NumberFormat("en-IN", {
			minimumFractionDigits: 2,
			maximumFractionDigits: 2,
		}).format((n || 0) / 1e7) +
		" Cr"
	);
}

function pct(actual, budget) {
	return budget > 0 ? Math.round((actual / budget) * 100) : 0;
}

// ERP names come with doubled spaces and often in capitals ("CAPITAL  EXPENSES").
function niceName(name) {
	const clean = String(name || "")
		.replace(/\s+/g, " ")
		.trim();
	return clean === clean.toUpperCase()
		? clean.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase())
		: clean;
}

const totals = computed(() => {
	const budget = tree.value.reduce((s, h) => s + treeTotal(h, nodeBudget), 0);
	const actual = tree.value.reduce((s, h) => s + treeTotal(h, nodeActual), 0);
	return { budget, actual, pct: pct(actual, budget) };
});

// Count-up / grow-in: `progress` runs 0 -> 1 (ease-out) each time new
// figures arrive; amounts, percentages and bar widths are multiplied by
// it. `progressLate` trails slightly so the actual bars fill in after the
// budget bars. Skipped (straight to 1) for "reduce motion" users.
const progress = ref(0);
const progressLate = ref(0);
let frame = 0;
const reduceMotion =
	typeof window !== "undefined" &&
	window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
function animateIn() {
	cancelAnimationFrame(frame);
	if (reduceMotion) {
		progress.value = progressLate.value = 1;
		return;
	}
	const start = performance.now();
	const duration = 1100;
	const ease = (x) => 1 - Math.pow(1 - Math.min(Math.max(x, 0), 1), 3);
	const step = (now) => {
		const t = (now - start) / duration;
		progress.value = ease(t);
		progressLate.value = ease((now - start - 180) / duration);
		if (t < 1 + 180 / duration) frame = requestAnimationFrame(step);
	};
	progress.value = progressLate.value = 0;
	frame = requestAnimationFrame(step);
}
onBeforeUnmount(() => cancelAnimationFrame(frame));

// Budget health for the title chip: Healthy below 85% used, Running hot
// from 85% to 100%, Over budget above 100%.
const health = computed(() => {
	const used = totals.value.pct;
	if (used > 100)
		return {
			label: "Over budget",
			title: `${used}% of the budget used so far`,
			chip: "bg-red-50 text-red-700 dark:bg-red-900/40 dark:text-red-300",
			heart: "fill-red-500 text-red-500",
		};
	if (used >= 85)
		return {
			label: "Running hot",
			title: `${used}% of the budget used so far`,
			chip: "bg-amber-50 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300",
			heart: "fill-amber-500 text-amber-500",
		};
	return {
		label: "Healthy",
		title: `${used}% of the budget used so far`,
		chip: "bg-green-50 text-green-700 dark:bg-green-900/40 dark:text-green-300",
		heart: "fill-green-500 text-green-500",
	};
});

const kpis = computed(() => {
	const p = progress.value;
	const real = totals.value;
	const t = { budget: real.budget * p, actual: real.actual * p, pct: Math.round(real.pct * p) };
	const left = (real.budget - real.actual) * p;
	return [
		{
			key: "budget",
			label: "Planned so far",
			icon: "wallet",
			tint: "bg-blue-50 text-blue-600 dark:bg-blue-900/40 dark:text-blue-300",
			value: fmtCr(t.budget),
			hint: `FY ${fy.value}, up to ${month.value}`,
		},
		{
			key: "actual",
			label: "Spent so far",
			icon: "receipt",
			tint: "bg-violet-50 text-violet-600 dark:bg-violet-900/40 dark:text-violet-300",
			value: fmtCr(t.actual),
			hint: "From the ERP",
		},
		{
			key: "util",
			label: "Budget used",
			icon: "gauge",
			tint: "bg-amber-50 text-amber-600 dark:bg-amber-900/40 dark:text-amber-300",
			value: `${t.pct}%`,
			bar: real.pct,
			valueClass: "",
			hint:
				real.pct > 100
					? "Over budget"
					: real.pct >= 60
					? "On track"
					: "Below 60% of budget",
		},
		real.budget - real.actual >= 0
			? {
					key: "left",
					label: "Still available",
					icon: "piggy-bank",
					tint: "bg-green-50 text-green-600 dark:bg-green-900/40 dark:text-green-300",
					value: fmtCr(left),
					hint: "Budget not yet spent",
			  }
			: {
					key: "left",
					label: "Overspent by",
					icon: "triangle-alert",
					tint: "bg-red-50 text-red-600 dark:bg-red-900/40 dark:text-red-300",
					value: fmtCr(-left),
					valueClass: "text-red-600 dark:text-red-400",
					hint: "Spent beyond the budget",
			  },
	];
});

const heads = computed(() =>
	tree.value
		.map((h) => {
			const budget = treeTotal(h, nodeBudget);
			const actual = treeTotal(h, nodeActual);
			return {
				name: h.name,
				label: niceName(h.name),
				budget,
				actual,
				pct: pct(actual, budget),
			};
		})
		.filter((h) => h.budget || h.actual)
);

const maxHead = computed(() =>
	Math.max(1, ...heads.value.map((h) => Math.max(h.budget, h.actual)))
);
function scaled(v) {
	return Math.max(0, (v / maxHead.value) * 100);
}

// Every sub-head (one level under a head), with its head's name.
const subHeads = computed(() => {
	const list = [];
	for (const h of tree.value) {
		for (const s of h.sub_heads || []) {
			const budget = treeTotal(s, nodeBudget);
			const actual = treeTotal(s, nodeActual);
			if (!budget && !actual) continue;
			list.push({
				key: `${h.name}/${s.name}`,
				label: niceName(s.name),
				head: niceName(h.name),
				budget,
				actual,
				pct: pct(actual, budget),
			});
		}
	}
	return list;
});

const topAreas = computed(() =>
	[...subHeads.value].sort((a, b) => b.actual - a.actual).slice(0, 5)
);

// Over budget: spent more than budgeted (and something was budgeted).
const overspent = computed(() =>
	subHeads.value
		.filter((s) => s.budget > 0 && s.actual > s.budget)
		.sort((a, b) => b.actual - b.budget - (a.actual - a.budget))

		.slice(0, 4)
);

// Same default as Monthly MIS: the current financial year (if listed)
// and the previous, completed month.
function defaultPeriod(years) {
	const now = new Date();
	const y = now.getFullYear();
	const m = now.getMonth() + 1;
	const curFY = (m >= 4 ? y : y - 1) + "-" + String(m >= 4 ? y + 1 : y).slice(-2);
	const year = years.includes(curFY) ? curFY : years[0];
	const prevM = m === 1 ? 12 : m - 1;
	const name = [
		"January",
		"February",
		"March",
		"April",
		"May",
		"June",
		"July",
		"August",
		"September",
		"October",
		"November",
		"December",
	][prevM - 1];
	return { year, month: MONTHS.includes(name) ? name : "March" };
}

let requestId = 0;
async function load() {
	if (!fy.value || !month.value) return;
	const id = ++requestId;
	loading.value = true;
	error.value = false;
	try {
		// No unit passed: the server scopes this to the caller's own units.
		const result = await call("budget_mis.api.budget_vs_actual.get_combined_actuals_report", {
			financial_year: fy.value,
			month: month.value,
		});
		if (id !== requestId) return;
		tree.value = Array.isArray(result) ? result : [];
		animateIn();
	} catch {
		if (id !== requestId) return;
		tree.value = [];
		error.value = true;
	} finally {
		if (id === requestId) loading.value = false;
	}
}

watch([fy, month], load);

onMounted(async () => {
	try {
		const [yearRows, units] = await Promise.all([
			call("budget_mis.api.filter_options.get_financial_year_list"),
			call("budget_mis.api.filter_options.get_units"),
		]);
		const unitNames = (units?.data || []).map((u) => u.value).filter(Boolean);
		if (units?.restricted) {
			if (!unitNames.length) {
				noAccess.value = true;
				loading.value = false;
				return;
			}
			scope.value = {
				all: false,
				label:
					unitNames.length <= 3
						? `Your units: ${unitNames.join(", ")}`
						: `Your ${unitNames.length} units`,
				title: unitNames.join(", "),
			};
		} else {
			scope.value = { all: true, label: "All units", title: "You can see every unit" };
		}
		const years = (yearRows || []).map((r) => r.financial_year).filter(Boolean);
		if (!years.length) {
			error.value = true;
			loading.value = false;
			return;
		}
		const d = defaultPeriod(years);
		month.value = d.month;
		fy.value = d.year; // the watcher loads the figures
	} catch {
		error.value = true;
		loading.value = false;
	}
});
</script>

<style scoped>
/* Dedicated classes: frappe-ui's text-size utilities carry their own
font weight, which would win over a plain font-* utility. */
.ov-title {
	font-size: 1rem;
	font-weight: 600;
	line-height: 1.5rem;
}
.ov-card-title {
	font-size: 0.8125rem;
	font-weight: 600;
	line-height: 1.375rem;
}
.ov-kpi {
	font-size: 1rem;
	font-weight: 700;
	line-height: 1.375rem;
	letter-spacing: -0.01em;
}
.ov-kpi-full {
	font-size: 0.8125rem;
	letter-spacing: 0;
	overflow-wrap: anywhere;
}

/* ---- Motion ---- */
/* Cards and sections fade and rise in, one after another. */
.ov-rise {
	animation: ov-rise 0.5s cubic-bezier(0.22, 1, 0.36, 1) both;
}
@keyframes ov-rise {
	from {
		opacity: 0;
		transform: translateY(10px);
	}
	to {
		opacity: 1;
		transform: none;
	}
}
/* KPI icons pop in. */
.ov-icon-pop {
	animation: ov-pop 0.45s cubic-bezier(0.34, 1.56, 0.64, 1) both;
}
@keyframes ov-pop {
	from {
		opacity: 0;
		transform: scale(0.6);
	}
	to {
		opacity: 1;
		transform: scale(1);
	}
}
/* Watch-list and table rows slide in from the left. */
.ov-slide {
	animation: ov-slide 0.45s ease-out both;
}
@keyframes ov-slide {
	from {
		opacity: 0;
		transform: translateX(-8px);
	}
	to {
		opacity: 1;
		transform: none;
	}
}
/* The pulse icon beats, with a soft ring rippling out. */
.ov-beat {
	animation: ov-beat 2.4s ease-in-out infinite;
}
.ov-beat::after {
	content: "";
	position: absolute;
	inset: 0;
	border-radius: 9999px;
	box-shadow: 0 0 0 0 rgba(244, 63, 94, 0.35);
	animation: ov-ripple 2.4s ease-out infinite;
}
@keyframes ov-beat {
	0%,
	40%,
	100% {
		transform: scale(1);
	}
	10% {
		transform: scale(1.14);
	}
	20% {
		transform: scale(0.97);
	}
	30% {
		transform: scale(1.08);
	}
}
@keyframes ov-ripple {
	0% {
		box-shadow: 0 0 0 0 rgba(244, 63, 94, 0.35);
	}
	60%,
	100% {
		box-shadow: 0 0 0 8px rgba(244, 63, 94, 0);
	}
}
/* The little heart in the health chip beats in time with the title icon. */
.ov-heart {
	animation: ov-beat 2.4s ease-in-out infinite;
}
/* Over-budget percentages breathe gently. */
.ov-alert {
	animation: ov-alert 2s ease-in-out infinite;
}
@keyframes ov-alert {
	0%,
	100% {
		opacity: 1;
	}
	50% {
		opacity: 0.55;
	}
}
@media (prefers-reduced-motion: reduce) {
	.ov-rise,
	.ov-icon-pop,
	.ov-slide,
	.ov-beat,
	.ov-beat::after,
	.ov-heart,
	.ov-alert {
		animation: none;
	}
}
</style>
