<template>
	<component
		:is="clickable ? 'button' : 'div'"
		class="w-full text-left flex flex-col gap-2 rounded-xl bg-surface-white shadow-[0_4px_16px_rgba(15,23,42,0.12),0_1px_3px_rgba(15,23,42,0.08)] transition-all"
		:class="[
			large ? 'p-3.5' : 'p-3',
			clickable
				? 'cursor-pointer hover:shadow-[0_10px_28px_rgba(15,23,42,0.18),0_2px_6px_rgba(15,23,42,0.1)] active:scale-[0.995] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2'
				: '',
		]"
		:aria-label="`${label}: ${utilPct}% utilised`"
		@click="clickable && $emit('click')"
	>
		<header class="flex items-start gap-2">
			<span
				class="flex size-7 shrink-0 items-center justify-center rounded-lg bg-[#EAF3FF] text-[#2F80ED] dark:bg-[#1c2a3f] dark:text-[#6aa8ff]"
			>
				<FeatherIcon :name="icon" class="size-4" />
			</span>
			<div class="min-w-0 flex-1">
				<h3
					class="whitespace-nowrap text-[13px] font-semibold leading-tight text-ink-gray-9"
				>
					{{ label }}
				</h3>
				<div v-if="subtitle" class="text-[10px] leading-tight text-ink-gray-5">
					{{ subtitle }}
				</div>
			</div>
			<Badge :theme="status.theme" variant="subtle" size="sm" :label="status.label">
				<template #prefix><FeatherIcon :name="status.icon" class="size-3" /></template>
			</Badge>
		</header>

		<div class="flex items-center gap-3">
			<!-- Ring: % used -->
			<div class="relative size-[48px] shrink-0">
				<svg viewBox="0 0 100 100" class="size-full -rotate-90" aria-hidden="true">
					<circle
						cx="50"
						cy="50"
						r="42"
						fill="none"
						stroke-width="10"
						class="bac-track"
					/>
					<circle
						cx="50"
						cy="50"
						r="42"
						fill="none"
						stroke-width="10"
						stroke-linecap="round"
						:stroke="status.color"
						:stroke-dasharray="dash"
						class="bac-arc"
					/>
				</svg>
				<div
					class="absolute inset-0 flex flex-col items-center justify-center leading-none"
				>
					<span class="text-[12px] font-bold" :style="{ color: status.color }"
						>{{ utilPct }}%</span
					>
					<span class="text-[6px] font-semibold uppercase tracking-wider text-ink-gray-5"
						>used</span
					>
				</div>
			</div>

			<!-- Three aligned rows: label left, value right, never wrap -->
			<dl class="bac-rows min-w-0 flex-1">
				<div
					v-for="m in metrics"
					:key="m.label"
					class="flex items-baseline justify-between gap-2 py-1 first:pt-0 last:pb-0"
				>
					<dt
						class="flex items-center gap-1.5 text-[13px] font-semibold uppercase tracking-wide text-ink-gray-9"
					>
						<span
							class="flex size-5 shrink-0 items-center justify-center rounded-md"
							:style="{ background: m.color + '1f', color: m.color }"
						>
							<FeatherIcon :name="m.icon" class="size-3" /> </span
						>{{ m.label }}
					</dt>
					<dd class="bac-num">{{ m.value }}</dd>
				</div>
			</dl>
		</div>

		<div class="flex items-center justify-between text-[10px] text-ink-gray-5">
			<span>{{ utilPct }}% used</span>
			<span class="font-semibold text-ink-gray-8">{{ remainingPct }}% remaining</span>
		</div>
	</component>
</template>

<script setup>
// Budget vs Actuals summary card (Grand Total via `large`, Expense / Sub Heads
// at default size; `small` is accepted for compatibility and renders the same
// layout). Ring = % used; Budget / Actual / Variance are three aligned rows
// with one shared number size, so every card has the same height and long
// "full numbers" never wrap. Grids that hold these cards size their columns
// from the content (see BudgetActualsBreakdown.vue).
import { computed } from "vue";
import { Badge, FeatherIcon } from "frappe-ui";

const CIRC = 2 * Math.PI * 42;

const props = defineProps({
	label: { type: String, required: true },
	subtitle: { type: String, default: "" },
	icon: { type: String, default: "bar-chart-2" },
	budget: { type: Number, required: true },
	actual: { type: Number, required: true },
	large: { type: Boolean, default: false },
	small: { type: Boolean, default: false },
	clickable: { type: Boolean, default: false },
	formatAmount: { type: Function, required: true },
	// Kept for API compatibility; status colours are derived here.
	utilizationColor: { type: Function, default: null },
});

defineEmits(["click"]);

const varianceAmount = computed(() => props.budget - props.actual);
const overBudget = computed(() => varianceAmount.value < 0);
const utilPct = computed(() =>
	props.budget ? Math.round((props.actual / props.budget) * 100) : 0
);
const remainingPct = computed(() => Math.max(0, 100 - utilPct.value));
const dash = computed(() => `${(Math.min(100, utilPct.value) / 100) * CIRC} ${CIRC}`);

// Utilisation bands: 80%+ is healthy (green), below 80% is yellow, and
// anything over 100% is red. Each band carries an icon, not just a colour.
const status = computed(() => {
	if (utilPct.value > 100) {
		return { label: "Over budget", icon: "alert-triangle", theme: "red", color: "#dc2626" };
	}
	if (utilPct.value >= 80) {
		return { label: "On track", icon: "check-circle", theme: "green", color: "#16a34a" };
	}
	return { label: "Under target", icon: "clock", theme: "orange", color: "#d97706" };
});

const metrics = computed(() => [
	{ label: "Budget", icon: "target", value: props.formatAmount(props.budget), color: "#2563eb" },
	{
		label: "Actual",
		icon: "trending-up",
		value: props.formatAmount(props.actual),
		color: status.value.color,
	},
	{
		label: overBudget.value ? "Over budget" : "Variance",
		icon: "pie-chart",
		value: props.formatAmount(Math.abs(varianceAmount.value)),
		color: overBudget.value ? "#dc2626" : "#16a34a",
	},
]);
</script>

<style scoped>
.bac-track {
	stroke: var(--surface-gray-3, #ecedef);
}
.bac-arc {
	transition: stroke-dasharray 0.5s ease;
}
.bac-rows > * + * {
	border-top: 1px solid var(--outline-gray-1, #f0f1f3);
}
/* One size for all three headline numbers; rem so it follows index.css's
DPI-aware root font size. */
.bac-num {
	font-size: 13px;
	font-weight: 600;
	line-height: 1.2;
	white-space: nowrap;
	font-variant-numeric: tabular-nums;
	color: var(--ink-gray-9, #111);
}
</style>
