<template>
	<AppLayout fill-height>
		<div class="flex h-full min-h-0 min-w-0 flex-col gap-3">
			<!-- Filters: exactly 5 per row, any further fields wrap to their own
      row (a plain 5-col grid rather than flex-wrap, so the count per row
      never depends on how much width happens to be left over) - same
      fixed-5-column convention every filter row in the app now uses. -->
			<div class="flex flex-shrink-0 flex-col gap-3">
				<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
					<div>
						<label
							class="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400"
							>Financial Year</label
						>
						<MultiSelect
							v-model="financialYearSelection"
							:options="financialYearOptions"
							placeholder="Select year"
							class="w-full"
						/>
					</div>
					<div>
						<label
							class="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400"
							>Operating Units</label
						>
						<MultiSelect
							v-model="themeSelection"
							:options="themeOptions"
							:loading="themeLoading || themeMappingLoading"
							placeholder="All operating units"
							class="w-full"
						/>
						<p
							v-if="themeMappingEmpty"
							class="mt-1 text-[0.6875rem] text-amber-600 dark:text-amber-400"
						>
							No units/cost centers are set up for this Operating Unit yet - showing
							all data instead.
						</p>
					</div>
					<div>
						<label
							class="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400"
							>Unit</label
						>
						<MultiSelect
							v-model="filters.units"
							:options="unitOptions"
							placeholder="All units"
							class="w-full"
						/>
					</div>
					<div>
						<label
							class="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400"
							>Cost Center</label
						>
						<MultiSelect
							v-model="filters.costCenters"
							:options="costCenterOptions"
							:disabled="!filters.units.length"
							placeholder="All cost centers"
							class="w-full"
						/>
					</div>
					<div>
						<label
							class="mb-1 block text-xs font-medium text-gray-600 dark:text-gray-400"
							>Location Code</label
						>
						<MultiSelect
							v-model="filters.locationCodes"
							:options="locationCodeOptions"
							:disabled="!filters.units.length"
							placeholder="All location codes"
							class="w-full"
						/>
					</div>
				</div>
				<Button variant="outline" theme="gray" class="self-start" @click="clearFilters">
					<template #prefix>
						<FeatherIcon name="x-circle" class="h-4 w-4" />
					</template>
					Clear Filters
				</Button>
			</div>

			<ErrorMessage v-if="reportError" :message="reportErrorMessage" />

			<template v-else>
				<!-- Summary cards + pie -->
				<div v-if="expenseHeads.length" class="flex flex-shrink-0 flex-col gap-2">
					<div class="flex items-center justify-between">
						<div
							class="text-xs font-semibold uppercase tracking-wide text-gray-900 dark:text-gray-300"
						>
							Budget Summary
						</div>
						<Switch v-model="showFullNumbers" label="Show full numbers" />
					</div>
					<BudgetSummaryCards
						:heads="expenseHeads"
						:financial-year="filters.financialYear"
						:show-full-numbers="showFullNumbers"
					/>
				</div>

				<!-- Table controls -->
				<div class="flex flex-shrink-0 flex-wrap items-center justify-between gap-4">
					<FormControl
						type="text"
						v-model="searchQuery"
						placeholder="Search Expense / Sub Head / Item..."
						class="w-full max-w-sm"
					>
						<template #prefix>
							<FeatherIcon name="search" class="h-4 w-4 text-gray-400" />
						</template>
					</FormControl>
					<div class="flex flex-wrap items-center gap-5">
						<Switch v-model="expandQuarters" label="Expand Quarters" />
						<Switch v-model="expandItemsAll" label="Expand Items" />
						<Button
							variant="solid"
							theme="gray"
							:loading="exporting"
							@click="exportExcel"
						>
							<template #prefix>
								<FeatherIcon name="download" class="h-4 w-4" />
							</template>
							Export XLS
						</Button>
					</div>
				</div>

				<!-- Table - flex-1 so it fills whatever height remains below the
        filters/cards/search bar, whatever their own content-driven height
        turns out to be, instead of a guessed fixed height. min-h-0 is
        required for a flex child to shrink below its content size at all;
        min-h-[12rem] keeps it from collapsing to nothing if the content
        above happens to fill almost the whole page. -->
				<div class="relative min-h-[12rem] min-w-0 flex-1">
					<div v-if="reportLoading" class="h-full">
						<ReportSkeleton label="Loading budget summary..." :cols="6" :rows="10" />
					</div>
					<div
						v-else-if="!expenseHeads.length"
						class="flex h-full items-center justify-center text-center text-sm text-gray-500 dark:text-gray-400"
					>
						No budget data found for the selected filters.
					</div>
					<BudgetSummaryTable
						v-else
						class="max-h-full"
						:heads="filteredHeads"
						:expand-quarters="expandQuarters"
						:expanded-heads="expandedHeads"
						:expanded-sub-heads="expandedSubHeads"
						:expand-items-all="expandItemsAll"
						:expanded-quarter-keys="expandedQuarterKeys"
						:show-full-numbers="showFullNumbers"
						@toggle-head="toggleHead"
						@toggle-sub-head="toggleSubHead"
						@toggle-quarter="toggleQuarter"
					/>
				</div>
			</template>
		</div>

		<!-- A multi-sheet export (one sheet per cost center/location) can take
    noticeably longer than a normal click-and-done action - the Export
    button's own small spinner alone isn't enough feedback for that wait,
    so this covers the page with the same branded logo loader used
    everywhere else in the app while the file is being generated. -->
		<div
			v-if="exporting"
			class="fixed inset-0 z-50 flex items-center justify-center bg-white/80 dark:bg-gray-900/80"
		>
			<AppLoader variant="export" label="Generating your Excel file..." />
		</div>
	</AppLayout>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from "vue";
import { MultiSelect, FormControl, Button, FeatherIcon, Switch, ErrorMessage } from "frappe-ui";
import AppLayout from "@/layouts/AppLayout.vue";
import AppLoader from "@/components/AppLoader.vue";
import ReportSkeleton from "@/components/ReportSkeleton.vue";
import BudgetSummaryCards from "@/components/BudgetSummaryCards.vue";
import BudgetSummaryTable from "@/components/BudgetSummaryTable.vue";
import { setPageTitle } from "@/data/pageTitle";
import { call } from "@/data/decrypt";
import { downloadXlsx } from "@/data/foundationConsolidatedData";
import { toastReportLoaded, toastReportError } from "@/utils/reportToast";

onMounted(() => setPageTitle("Budget Summary"));

const filters = reactive({
	financialYear: "",
	units: [],
	costCenters: [],
	locationCodes: [],
});

const financialYearOptions = ref([]);
const unitOptions = ref([]);
const costCenterOptions = ref([]);
const locationCodeOptions = ref([]);

const expenseHeads = ref([]);
const reportLoading = ref(false);
const reportError = ref(null);

const showFullNumbers = ref(false);
const expandItemsAll = ref(false);
const expandedHeads = reactive(new Set());
const expandedSubHeads = reactive(new Set());
const expandedQuarterKeys = reactive(new Set());
const searchQuery = ref("");

const ALL_QUARTER_KEYS = ["q1", "q2", "q3", "q4"];

// "Expand Quarters" checkbox is a bulk convenience over the same
// per-quarter state that clicking a quarter's own header toggles - checked
// only when every quarter happens to be open, and toggling it opens/closes
// them all at once rather than tracking a separate all-or-nothing flag.
const expandQuarters = computed({
	get: () => ALL_QUARTER_KEYS.every((k) => expandedQuarterKeys.has(k)),
	set: (value) => {
		expandedQuarterKeys.clear();
		if (value) ALL_QUARTER_KEYS.forEach((k) => expandedQuarterKeys.add(k));
	},
});

function toggleQuarter(key) {
	if (expandedQuarterKeys.has(key)) expandedQuarterKeys.delete(key);
	else expandedQuarterKeys.add(key);
}

const reportErrorMessage = computed(() => {
	const e = reportError.value;
	return e?.messages?.[0] || e?.message || "Something went wrong loading the budget summary.";
});

// Financial Year uses MultiSelect too (matching Unit/Cost Center/Location
// Code's size and style), but the report only ever supports one year at a
// time - this wrapper keeps filters.financialYear a plain string for the
// rest of the page while exposing the array shape MultiSelect expects.
// Picking a second year replaces the first rather than adding to it.
const financialYearSelection = computed({
	get: () => (filters.financialYear ? [filters.financialYear] : []),
	set: (values) => {
		filters.financialYear = values.length ? values[values.length - 1] : "";
	},
});

// frappe-ui's MultiSelect search calls value.toLowerCase(), so every option label and
// value must be a string. Cost Center doc names are numeric (e.g. 1381), which crashed
// the dropdown on the first typed character.
function toOptions(list) {
	return (list || [])
		.filter((o) => o.value)
		.map((o) => ({ label: String(o.label ?? o.value), value: String(o.value) }));
}

async function loadFinancialYears() {
	const rows = await call("budget_mis.api.filter_options.get_financial_year_list");
	financialYearOptions.value = (rows || []).map((r) => ({
		label: r.financial_year,
		value: r.financial_year,
	}));
	if (!filters.financialYear && financialYearOptions.value.length) {
		filters.financialYear = defaultFinancialYear(financialYearOptions.value);
	}
}

function defaultFinancialYear(options) {
	// Apr-Mar fiscal year: before April, the "current" FY started last
	// calendar year. Falls back to the newest option if nothing matches.
	const now = new Date();
	const fyStartYear = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
	const label = `${fyStartYear}-${String((fyStartYear + 1) % 100).padStart(2, "0")}`;
	const match = options.find((o) => o.value === label);
	return match ? match.value : options[0].value;
}

async function loadUnits() {
	const r = await call("budget_mis.api.filter_options.get_units");
	unitOptions.value = toOptions(r?.data);
}

// --- Operating Units (theme) filter -----------------------------------
// Same cascade as BudgetActualsBreakdown.vue's own Operating Units filter:
// picking a theme resolves to a set of Unit/Cost Center/Location Code
// values via get_theme_mappings and overwrites those selections - the
// backend never sees "theme" itself. Budget Summary is budget-only (no
// actuals call), so unlike BudgetActualsBreakdown this only needs each
// mapping's budget-side (value), never its erp_cost_center_value/erp_loc_value.
const themeOptions = ref([]);
const themeLoading = ref(false);
const themeMappingLoading = ref(false);
const themeMappingEmpty = ref(false);
const themeLabelToName = reactive({});
const themeSelectionNames = ref([]);
const themeSelection = computed({
	get: () =>
		themeSelectionNames.value
			.map((name) => Object.entries(themeLabelToName).find(([, v]) => v === name)?.[0])
			.filter(Boolean),
	set: (labels) => {
		themeSelectionNames.value = labels.map((label) => themeLabelToName[label]).filter(Boolean);
		applyThemeSelection();
	},
});

async function loadThemes() {
	themeLoading.value = true;
	try {
		const rows = await call("budget_mis.api.filter_options.get_theme");
		for (const key of Object.keys(themeLabelToName)) delete themeLabelToName[key];
		themeOptions.value = (rows || []).map((d) => {
			themeLabelToName[d.number_card_title] = d.name;
			return { label: d.number_card_title, value: d.number_card_title };
		});
	} finally {
		themeLoading.value = false;
	}
}

let suppressUnitWatch = false;
let themeMappingToken = 0;
async function applyThemeSelection() {
	const token = ++themeMappingToken;

	if (!themeSelectionNames.value.length) {
		themeMappingEmpty.value = false;
		suppressUnitWatch = true;
		filters.units = [];
		await nextTick();
		suppressUnitWatch = false;
		costCenterOptions.value = [];
		locationCodeOptions.value = [];
		filters.costCenters = [];
		filters.locationCodes = [];
		return;
	}

	themeMappingLoading.value = true;
	let results;
	try {
		results = await Promise.all(
			themeSelectionNames.value.map((name) =>
				call("budget_mis.api.filter_options.get_theme_mappings", { theme_name: name })
			)
		);
	} catch (e) {
		if (token === themeMappingToken) themeMappingLoading.value = false;
		window.alert(
			e?.messages?.[0] ||
				e?.message ||
				"Could not load the selected Operating Unit(s) - filters were not changed."
		);
		return;
	}
	if (token !== themeMappingToken) return;

	const unitVals = new Map();
	const ccVals = new Map();
	const locVals = new Map();
	for (const r of results) {
		for (const u of r?.units || []) unitVals.set(u.value, u);
		for (const c of r?.cost_centers || []) {
			if (c.value) ccVals.set(c.value, c);
		}
		for (const l of r?.location_codes || []) {
			if (l.value) locVals.set(l.value, l);
		}
	}

	suppressUnitWatch = true;
	filters.units = [...unitVals.keys()];
	await nextTick();
	suppressUnitWatch = false;

	costCenterOptions.value = [...ccVals.values()].map((c) => ({
		label: String(c.label ?? c.value),
		value: String(c.value),
	}));
	locationCodeOptions.value = [...locVals.values()].map((l) => ({
		label: String(l.label ?? l.value),
		value: String(l.value),
	}));
	filters.costCenters = [...ccVals.keys()].map(String);
	filters.locationCodes = [...locVals.keys()].map(String);
	themeMappingEmpty.value = !unitVals.size && !ccVals.size && !locVals.size;
	themeMappingLoading.value = false;
	loadReport();
}

async function loadCostCenters() {
	if (!filters.units.length) {
		costCenterOptions.value = [];
		return;
	}
	const r = await call("budget_mis.api.filter_options.get_cost_centers_by_set_id", {
		units: filters.units.join(","),
	});
	costCenterOptions.value = toOptions(r?.data);
}

async function loadLocationCodes() {
	if (!filters.units.length) {
		locationCodeOptions.value = [];
		return;
	}
	const r = await call("budget_mis.api.filter_options.get_location_codes_by_unit", {
		unit: filters.units.join(","),
	});
	locationCodeOptions.value = toOptions(r?.data);
}

async function loadReport() {
	if (!filters.financialYear) return;
	reportLoading.value = true;
	reportError.value = null;
	try {
		const result = await call("budget_mis.api.budget_summary.get_budget_summary", {
			financial_year: filters.financialYear,
			units: filters.units.join(",") || undefined,
			cost_center: filters.costCenters.join(",") || undefined,
			location_code: filters.locationCodes.join(",") || undefined,
		});
		expenseHeads.value = result || [];
		toastReportLoaded("Budget Summary", expenseHeads.value.length);
	} catch (e) {
		reportError.value = e;
		expenseHeads.value = [];
		toastReportError("Budget Summary", e);
	} finally {
		reportLoading.value = false;
	}
}

function clearFilters() {
	themeSelectionNames.value = [];
	filters.units = [];
	filters.costCenters = [];
	filters.locationCodes = [];
	if (financialYearOptions.value.length) {
		filters.financialYear = defaultFinancialYear(financialYearOptions.value);
	}
}

function resetExpandState() {
	expandedHeads.clear();
	expandedSubHeads.clear();
	expandedQuarterKeys.clear();
	expandItemsAll.value = false;
	searchQuery.value = "";
}

function toggleHead(name) {
	if (expandedHeads.has(name)) expandedHeads.delete(name);
	else expandedHeads.add(name);
}

function toggleSubHead(key) {
	if (expandedSubHeads.has(key)) expandedSubHeads.delete(key);
	else expandedSubHeads.add(key);
}

watch(
	() => filters.financialYear,
	() => {
		resetExpandState();
		loadReport();
	}
);

watch(
	() => filters.units.slice(),
	async (newUnits, oldUnits) => {
		if (suppressUnitWatch) return;
		const changed = JSON.stringify(newUnits) !== JSON.stringify(oldUnits || []);
		if (!changed) return;
		filters.costCenters = [];
		filters.locationCodes = [];
		await Promise.all([loadCostCenters(), loadLocationCodes()]);
		loadReport();
	}
);

watch(
	() => filters.costCenters.slice(),
	(a, b) => {
		if (JSON.stringify(a) !== JSON.stringify(b || [])) loadReport();
	}
);

watch(
	() => filters.locationCodes.slice(),
	(a, b) => {
		if (JSON.stringify(a) !== JSON.stringify(b || [])) loadReport();
	}
);

function matchesSearch(name, glCode) {
	const q = searchQuery.value.trim().toLowerCase();
	if (!q) return true;
	return (
		(name || "").toLowerCase().includes(q) ||
		String(glCode || "")
			.toLowerCase()
			.includes(q)
	);
}

const filteredHeads = computed(() => {
	const q = searchQuery.value.trim();
	if (!q) return expenseHeads.value;

	const filterItems = (items) => (items || []).filter((i) => matchesSearch(i.name, i.gl_code));

	return expenseHeads.value
		.map((head) => {
			const headMatches = matchesSearch(head.name, null);
			const items = filterItems(head.items);
			const subHeads = (head.sub_heads || [])
				.map((sub) => ({ ...sub, items: filterItems(sub.items) }))
				.filter((sub) => headMatches || matchesSearch(sub.name, null) || sub.items.length);
			if (!headMatches && !items.length && !subHeads.length) return null;
			return { ...head, items: headMatches ? head.items : items, sub_heads: subHeads };
		})
		.filter(Boolean);
});

const exporting = ref(false);

async function exportExcel() {
	exporting.value = true;
	try {
		const result = await call("budget_mis.api.budget_summary.export_phase_sheet_excel", {
			financial_year: filters.financialYear || "",
			units: filters.units.join(","),
			cost_center: filters.costCenters.join(","),
			location_code: filters.locationCodes.join(","),
		});
		if (!downloadXlsx(result)) window.alert("Export failed — no data returned.");
	} catch (e) {
		window.alert(e?.messages?.[0] || e?.message || "Export failed.");
	} finally {
		exporting.value = false;
	}
}

onMounted(async () => {
	await loadFinancialYears();
	await loadUnits();
	loadThemes();
	loadReport();
});
</script>
