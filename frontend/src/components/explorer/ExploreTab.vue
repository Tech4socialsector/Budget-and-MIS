<template>
	<div ref="rootRef" class="tfss ex">
		<div class="ex-bar">
			<label v-if="data" class="ex-search" @click.stop>
				<svg
					width="16"
					height="16"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="2.4"
					stroke-linecap="round"
					aria-hidden="true"
				>
					<circle cx="11" cy="11" r="7" />
					<path d="m20 20-3.5-3.5" />
				</svg>
				<input
					v-model="q"
					type="search"
					placeholder="Search unit, location, expense…"
					autocomplete="off"
					aria-label="Search"
					@keydown="onSearchKey"
					@focus="suggOpen = true"
				/>
				<div v-if="suggOpen && q.trim().length >= 2" class="ex-sugg">
					<template v-if="sugg.length">
						<template v-for="g in suggGroups" :key="g.k">
							<div class="sg">{{ plural(g.k) }}</div>
							<div
								v-for="s in g.items"
								:key="s.i"
								class="si"
								:class="{ on: s.i === suggIdx }"
								@mousedown.prevent="pick(s.i)"
							>
								<span>{{ s.v }}</span
								><small>{{ FACETS[g.k].label }}</small>
							</div>
						</template>
					</template>
					<div v-else class="sg">Nothing by that name. Try fewer letters.</div>
				</div>
			</label>
			<span class="ex-sp" />
			<div class="ex-period">
				<select
					:value="financialYear"
					class="t-select ex-fy"
					aria-label="Financial year"
					@change="setFy($event.target.value)"
				>
					<option v-if="!financialYear" value="" disabled>Year</option>
					<option v-for="fy in fyOptions" :key="fy" :value="fy">{{ fy }}</option>
				</select>
				<label class="ex-full" title="Show amounts in full instead of crores">
					<input v-model="fullNumbers" type="checkbox" /> Full numbers
				</label>
			</div>
		</div>

		<ErrorMessage v-if="error" :message="errorMessage" />
		<div v-else-if="!financialYear || (loading && !data)" class="t-panel">
			<ReportSkeleton variant="dashboard" label="Loading budget and actuals…" />
		</div>
		<template v-else-if="data">
			<div class="ex-nums" :style="{ '--n': levels.length }">
				<!-- Time: the count lists months; the right half picks the period -->
				<div class="ex-num ex-time c1" :class="{ on: level === 'month' }">
					<button
						class="nb"
						:disabled="level !== 'month' && counts.month <= 1"
						:title="counts.month > 1 ? 'Show months' : 'Only one: nothing to list'"
						@click="level !== 'month' && setBy('month')"
					>
						<span class="v t-num">{{ counts.month }}</span>
						<span class="l">{{ counts.month === 1 ? "Month" : "Months" }}</span>
					</button>
					<button
						class="nf act"
						:aria-expanded="timeOpen"
						aria-label="Choose the period"
						@click.stop="toggleTime"
					>
						<span class="cl">{{ periodShort }}</span
						><span aria-hidden="true">▾</span>
					</button>
				</div>
				<div
					v-for="(k, i) in levels"
					:key="k"
					class="ex-num"
					:class="[`c${((i + 1) % 2) + 1}`, { on: level === k }]"
				>
					<button
						class="nb"
						:disabled="level !== k && counts[k] <= 1"
						:title="
							level === k
								? 'Listed below'
								: counts[k] > 1
								? `Show ${plural(k).toLowerCase()}`
								: 'Only one: nothing to list'
						"
						@click="level !== k && setBy(k)"
					>
						<span class="v t-num">{{ counts[k] }}</span>
						<span class="l">{{ counts[k] === 1 ? FACETS[k].label : plural(k) }}</span>
					</button>
					<button
						:id="`ex-chip-${k}`"
						class="nf"
						:class="{ act: st.sel[k].size }"
						:aria-label="`Filter by ${FACETS[k].label}`"
						@click.stop="openPanel(k)"
					>
						<template v-if="st.sel[k].size">
							<span class="cl">{{
								st.sel[k].size === 1
									? [...st.sel[k]][0]
									: `${st.sel[k].size} chosen`
							}}</span>
							<span class="x" title="Remove" @click.stop="unset(k)">✕</span>
						</template>
						<template v-else>
							<svg
								width="15"
								height="15"
								viewBox="0 0 24 24"
								fill="none"
								stroke="currentColor"
								stroke-width="2.2"
								stroke-linecap="round"
								stroke-linejoin="round"
								aria-hidden="true"
							>
								<path d="M3 5h18l-7 8v6l-4-2v-4z" />
							</svg>
							<span class="fw">Filter</span>
						</template>
					</button>
				</div>
				<button class="ex-clear" :disabled="!anyChosen" @click="clearAll">
					Clear all filters
				</button>
			</div>

			<!-- a year with no budget yet still shows the page, with nil figures -->
			<div v-if="!current.length && anyChosen" class="t-panel ex-empty">
				Nothing has all of these.
				<button class="ex-link" @click="clearAll">Clear all filters</button>
			</div>
			<ExploreSummary
				v-else
				:financial-year="financialYear"
				:years="data.years"
				:last-periods="data.lastPeriods"
				:records="filteredAll"
				:current="current"
				:sel="st.sel"
				:level="level"
				:period="period"
				:full-numbers="fullNumbers"
				@open="openRow"
				@metric="(id) => popups?.openMetric(id, level || 'subou')"
			>
				<div v-if="!current.length" class="t-panel ex-empty">
					No budget or actuals for {{ financialYear }} yet.
				</div>
				<div v-else-if="!level" class="t-panel ex-empty">
					This is a single line: one type of expense in one month at one place. Its
					figures are above.
				</div>
				<template v-else>
					<div class="ex-sec">
						<h2>{{ plural(level) }}</h2>
						<span class="cnt">{{ results.length }}</span>
						<span class="ex-sp" />
						<SortSeg
							v-if="!ORDER[level]"
							:model-value="st.sort"
							@update:model-value="setSort"
						/>
					</div>
					<div class="ex-tbl">
						<table>
							<thead>
								<tr>
									<th>{{ FACETS[level].label }}</th>
									<th v-if="subKey">{{ FACETS[subKey].label }}</th>
									<th class="r">Budget</th>
									<th class="r">Actual</th>
									<th class="r">Utilisation</th>
									<th class="r">Variance</th>
									<th v-if="next" class="r">{{ plural(next) }}</th>
									<th />
								</tr>
							</thead>
							<tbody>
								<tr
									v-for="r in results.slice(0, shown)"
									:key="r.v"
									class="click"
									:class="{ ns: r.v === NON_STATE }"
									@click="openRow(level, r.v)"
								>
									<td class="b name" :title="r.v">{{ r.v }}</td>
									<td v-if="subKey" class="mute name">{{ r.sub }}</td>
									<td class="r t-num">{{ fmt(r.b) }}</td>
									<td class="r t-num">
										<span class="ib" :style="{ width: r.w + 'px' }" />{{
											fmt(r.a)
										}}
									</td>
									<td class="r t-num">
										{{ r.util == null ? "—" : r.util + "%" }}
									</td>
									<td class="r t-num">{{ signed(r.b - r.a) }}</td>
									<td v-if="next" class="r t-num">{{ r.nc }}</td>
									<td class="r"><span class="go">›</span></td>
								</tr>
							</tbody>
							<tfoot>
								<tr>
									<td class="b">Total</td>
									<td v-if="subKey" />
									<td class="r t-num">{{ fmt(total.b) }}</td>
									<td class="r t-num">{{ fmt(total.a) }}</td>
									<td class="r t-num">
										{{ total.util == null ? "—" : total.util + "%" }}
									</td>
									<td class="r t-num">{{ signed(total.b - total.a) }}</td>
									<td v-if="next" class="r t-num">
										{{ distinctCount(current, next) }}
									</td>
									<td />
								</tr>
							</tfoot>
						</table>
					</div>
					<button
						v-if="results.length > shown"
						class="t-btn ex-more"
						@click="shown = Infinity"
					>
						Show all {{ results.length }}
					</button>
				</template>
			</ExploreSummary>

			<ExplorePopups
				ref="popups"
				:data="data"
				:financial-year="financialYear"
				perspective="org"
				:sel="st.sel"
				:period="period"
				:full-numbers="fullNumbers"
			/>
		</template>

		<Teleport to="body">
			<div v-if="timeOpen" class="tfss">
				<div class="ex-tbk" @click="timeOpen = false" />
				<div class="ex-tp" :style="timePos" @click.stop>
					<div class="ex-tpr">
						<template v-if="data">
							<select
								:value="period.mode"
								class="t-select"
								aria-label="Period"
								@change="setPeriodMode($event.target.value)"
							>
								<option value="ytd">YTD</option>
								<option value="month">Month</option>
								<option value="range">Range</option>
							</select>
							<template v-if="period.mode === 'ytd'">
								<span class="ex-ytd">Apr –</span>
								<select
									:value="period.thru"
									class="t-select"
									aria-label="Year to date through"
									@change="setTo(Number($event.target.value))"
								>
									<option v-for="m in monthOptions" :key="m" :value="m">
										{{ MONTHS[m] }}
									</option>
								</select>
							</template>
							<select
								v-else
								:value="period.from"
								class="t-select"
								:aria-label="period.mode === 'month' ? 'Month' : 'From'"
								@change="setFrom(Number($event.target.value))"
							>
								<option v-for="m in monthOptions" :key="m" :value="m">
									{{ MONTHS[m] }}
								</option>
							</select>
							<template v-if="period.mode === 'range'">
								<span class="ex-dash">–</span>
								<select
									:value="period.thru"
									class="t-select"
									aria-label="To"
									@change="setTo(Number($event.target.value))"
								>
									<option v-for="m in monthOptions" :key="m" :value="m">
										{{ MONTHS[m] }}
									</option>
								</select>
							</template>
						</template>
					</div>
					<button class="t-btn ex-tpd" @click="timeOpen = false">Done</button>
				</div>
			</div>
			<div v-if="panel" class="tfss">
				<div class="ex-fbk" @click="closePanel" />
				<div
					ref="panelRef"
					class="ex-fp"
					:style="panelPos"
					role="dialog"
					:aria-label="`Filter by ${FACETS[panel].label}`"
				>
					<div class="fh">
						<b>{{ FACETS[panel].label }}</b>
						<button class="ex-link" @click="clearPanel">Clear</button>
					</div>
					<input
						ref="panelInput"
						v-model="panelQ"
						:placeholder="`Search ${plural(panel).toLowerCase()}…`"
						autocomplete="off"
						@keydown.esc="closePanel"
					/>
					<div class="fl">
						<label
							v-for="o in panelOptions"
							:key="o.v"
							:class="{ z: !o.amount && !o.on, ns: o.v === NON_STATE }"
						>
							<input
								type="checkbox"
								:checked="o.on"
								:disabled="!o.amount && !o.on"
								@change="tick(o.v, $event.target.checked)"
							/>
							<span>{{ o.v }}</span>
							<small class="t-num">{{ o.amount ? fmt(o.amount) : "none" }}</small>
						</label>
						<div v-if="!panelOptions.length" class="fmore">Nothing matches</div>
					</div>
					<div class="ff">
						<span>{{
							st.sel[panel].size
								? `${st.sel[panel].size} chosen`
								: `Amounts are budget, ${period.label}`
						}}</span>
						<button class="t-btn primary" @click="closePanel">Done</button>
					</div>
				</div>
			</div>
		</Teleport>
		<div v-if="toast" class="ex-toast" role="status">{{ toast }}</div>
	</div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { ErrorMessage } from "frappe-ui";
import ReportSkeleton from "@/components/ReportSkeleton.vue";
import ExploreSummary from "@/components/explorer/ExploreSummary.vue";
import ExplorePopups from "@/components/explorer/ExplorePopups.vue";
import SortSeg from "@/components/explorer/SortSeg.vue";
import { call } from "@/data/decrypt";
import {
	FACETS,
	FACET_KEYS,
	MONTHS,
	ORDER,
	nonStateLast,
	NON_STATE,
	SEARCH_KEYS,
	decode,
	distinctCount,
	fmtAmount,
	groupBy,
	passes,
	pickLevel,
	plural,
	queryFromState,
	resolvePeriod,
	signedAmount,
	stateFromQuery,
	sum,
	utilPct,
} from "@/data/explorerData";

const route = useRoute();
const router = useRouter();
const fullNumbers = ref(false);
const fmt = (n) => fmtAmount(n, fullNumbers.value);
const signed = (v) => signedAmount(v, fullNumbers.value);
const BAR = 64; // widest inline bar, px

// --- financial year: in the URL (?fy=), default the current one ----------------
const fyOptions = ref([]);
function currentFyLabel() {
	const now = new Date();
	const y = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
	return `${y}-${String((y + 1) % 100).padStart(2, "0")}`;
}
const financialYear = computed(() => {
	const q = route.query.fy;
	if (q && fyOptions.value.includes(q)) return q;
	const cur = currentFyLabel();
	return fyOptions.value.includes(cur) ? cur : fyOptions.value[0] || "";
});
async function loadFinancialYears() {
	try {
		const rows = await call("budget_mis.api.filter_options.get_financial_year_list");
		fyOptions.value = (rows || []).map((r) => r.financial_year).filter(Boolean);
	} catch (e) {
		error.value = e;
	}
}
loadFinancialYears();
function setFy(fy) {
	const query = { ...route.query };
	if (fy === currentFyLabel()) delete query.fy;
	else query.fy = fy;
	// A month chosen in one year means nothing in another: back to YTD.
	delete query.pm;
	delete query.pf;
	delete query.pt;
	router.push({ query });
}

// --- data --------------------------------------------------------------------
const data = ref(null);
const loading = ref(false);
const error = ref(null);
const errorMessage = computed(
	() =>
		error.value?.messages?.[0] ||
		error.value?.message ||
		"Something went wrong loading Explore."
);
let loadToken = 0;
async function load() {
	if (!financialYear.value) return;
	const token = ++loadToken;
	loading.value = true;
	error.value = null;
	try {
		const payload = await call("budget_mis.api.dashboard_explorer.get_explorer_data", {
			financial_year: financialYear.value,
		});
		if (token === loadToken) data.value = decode(payload);
	} catch (e) {
		if (token === loadToken) {
			error.value = e;
			data.value = null;
		}
	} finally {
		if (token === loadToken) loading.value = false;
	}
}
watch(financialYear, load, { immediate: true });

// --- state lives in the route query --------------------------------------------
const st = computed(() => stateFromQuery(route.query));
// The number cards, after Time. Clicking a count lists that level.
const LEVELS = ["ou", "subou", "state", "loc", "head"];
// Sub Head, Cost Center and Type of Expense have no card of their own, but one
// appears while it is filtered (from search), so it can be seen and cleared.
const levels = computed(() => [
	...LEVELS,
	...["sub", "cc", "type"].filter((k) => st.value.sel[k].size),
]);
const timeOpen = ref(false);
const timePos = ref({});
// The period panel opens under the Time card (a sheet on phones).
function toggleTime(e) {
	const r = e.currentTarget.closest(".ex-num").getBoundingClientRect();
	timePos.value = { top: `${r.bottom + 6}px`, left: `${r.left}px` };
	timeOpen.value = !timeOpen.value;
}
// What the Time card shows: "YTD Apr–Nov", "Oct", "Jun–Sep".
const periodShort = computed(() => {
	const p = period.value;
	if (p.mode === "ytd") return `YTD Apr–${MONTHS[p.thru]}`;
	return p.from === p.thru ? MONTHS[p.thru] : `${MONTHS[p.from]}–${MONTHS[p.thru]}`;
});
const Y = computed(() => (data.value ? data.value.years.length - 1 : 0));
const lastPeriod = computed(() => data.value?.lastPeriods?.[Y.value] || 0);
// YTD follows the latest month with actuals; a month or range is fixed.
const period = computed(() => resolvePeriod(st.value, lastPeriod.value));
const monthOptions = computed(() => [...Array(period.value.last + 1).keys()]);
const inPeriod = (r) => r.y === Y.value && r.m >= period.value.from && r.m <= period.value.thru;
// Router entries this tab pushed, so its own Back button only steps back
// within the tab.
const depth = ref(0);

function cloneState() {
	const s = st.value;
	return { ...s, sel: Object.fromEntries(FACET_KEYS.map((k) => [k, new Set(s.sel[k])])) };
}
function go(mutate, { replace = false } = {}) {
	const s = cloneState();
	mutate(s);
	const query = queryFromState(s, route.query);
	if (replace) return router.replace({ query });
	depth.value += 1;
	shown.value = SHOWN;
	return router.push({ query });
}
const rootRef = ref(null);
// A row opens its drill-down popup; the page behind stays as it is.
const popups = ref(null);
const openRow = (k, v) => popups.value?.openPath([[k, v]]);
const unset = (k) =>
	go((s) => {
		s.sel[k] = new Set();
		s.by = "";
	});
const clearAll = () =>
	go((s) => {
		FACET_KEYS.forEach((k) => (s.sel[k] = new Set()));
		s.by = "";
		s.sort = "";
	});
const setBy = (k) =>
	go((s) => {
		s.by = k;
		s.sort = "";
	});
const setSort = (v) => go((s) => (s.sort = v), { replace: true });
function setPeriodMode(mode) {
	const p = period.value;
	go((s) => {
		s.pm = mode === "ytd" ? "" : mode;
		s.pf = mode === "range" ? p.from : null;
		s.pt = mode === "ytd" && p.thru === p.last ? null : p.thru;
	});
}
function setFrom(m) {
	const p = period.value;
	go((s) => {
		if (p.mode === "month") {
			s.pt = m;
			return;
		}
		s.pf = m;
		s.pt = Math.max(m, p.thru);
	});
}
function setTo(m) {
	const p = period.value;
	go((s) => {
		// YTD to the latest month stays "latest", so it moves on with new actuals.
		s.pt = p.mode === "ytd" && m === p.last ? null : m;
		if (p.mode === "range") s.pf = Math.min(p.from, m);
	});
}
// Leaving the tab through browser Back pops our entries.
window.addEventListener("popstate", onPop);
function onPop() {
	if (depth.value > 0) depth.value -= 1;
	closePanel(false);
}
onBeforeUnmount(() => window.removeEventListener("popstate", onPop));

// --- what the filters give -----------------------------------------------------
const filteredAll = computed(() =>
	data.value ? data.value.records.filter((r) => passes(r, st.value.sel)) : []
);
const current = computed(() => filteredAll.value.filter(inPeriod));
const counts = computed(() =>
	Object.fromEntries(FACET_KEYS.map((k) => [k, distinctCount(current.value, k)]))
);
const level = computed(() => pickLevel(counts.value, levels.value, st.value.by));
const anyChosen = computed(() => FACET_KEYS.some((k) => st.value.sel[k].size));
const next = computed(() => {
	const lv = levels.value;
	const i = lv.indexOf(level.value);
	const cand = i >= 0 ? lv[i + 1] : null;
	return cand && !(st.value.sel[cand]?.size === 1) ? cand : null;
});
const SHOWN = 25;
const shown = ref(SHOWN);

// The column next to the name that says where a row belongs.
// No state against a location: one location can be mapped under more than one.
const SUBLINE = { cc: "subou", subou: "ou", type: "sub", sub: "head" };
const subKey = computed(() => {
	const sk = SUBLINE[level.value];
	return sk && !(st.value.sel[sk]?.size === 1) ? sk : null;
});
const total = computed(() => {
	const b = sum(current.value, "b");
	const a = sum(current.value, "a");
	return { b, a, util: utilPct(a, b) };
});
const results = computed(() => {
	const k = level.value;
	if (!k) return [];
	const nx = next.value;
	const sk = subKey.value;
	const rows = [...groupBy(current.value, k)].map(([v, rs]) => {
		const b = sum(rs, "b");
		const a = sum(rs, "a");
		const subs = sk ? [...new Set(rs.map((r) => r[sk]))] : [];
		return {
			v,
			b,
			a,
			util: utilPct(a, b),
			nc: nx ? distinctCount(rs, nx) : 0,
			sub:
				subs.length === 1
					? subs[0]
					: subs.length
					? `${subs.length} ${plural(sk).toLowerCase()}`
					: "",
		};
	});
	const order = ORDER[k];
	// Months and quarters always keep their own order.
	if (st.value.sort === "n" || order)
		rows.sort((x, y) =>
			order
				? order.indexOf(x.v) - order.indexOf(y.v)
				: String(x.v).localeCompare(String(y.v))
		);
	else rows.sort((x, y) => y.b - x.b || y.a - x.a);
	nonStateLast(rows);
	const mx = Math.max(1, ...rows.map((r) => r.a));
	rows.forEach((r) => (r.w = Math.round((Math.max(r.a, 0) / mx) * BAR)));
	return rows;
});

// --- filter panel ------------------------------------------------------------------
const panel = ref("");
const panelQ = ref("");
const panelRef = ref(null);
const panelInput = ref(null);
const panelPos = ref({});
let panelStart = null;

async function openPanel(k) {
	if (panel.value === k) return closePanel();
	suggOpen.value = false;
	panel.value = k;
	panelQ.value = "";
	panelStart = { ...route.query };
	await nextTick();
	placePanel();
	if (window.innerWidth > 760) panelInput.value?.focus();
}
function placePanel() {
	const chip = document.getElementById(`ex-chip-${panel.value}`);
	if (!chip || window.innerWidth <= 760) {
		panelPos.value = {};
		return;
	}
	const c = chip.getBoundingClientRect();
	const room = window.innerHeight - c.bottom - 20;
	const left = `${Math.max(12, Math.min(c.left, window.innerWidth - 392))}px`;
	panelPos.value =
		room < 300 && c.top > room
			? {
					left,
					bottom: `${window.innerHeight - c.top + 8}px`,
					maxHeight: `${Math.min(480, c.top - 20)}px`,
			  }
			: { left, top: `${c.bottom + 8}px`, maxHeight: `${Math.min(480, room)}px` };
}
function closePanel(commit = true) {
	if (!panel.value) return;
	panel.value = "";
	if (!commit || !panelStart) return;
	const now = { ...route.query };
	if (JSON.stringify(now) !== JSON.stringify(panelStart)) {
		// The whole visit to the panel becomes one Back step.
		router.replace({ query: panelStart }).then(() => {
			depth.value += 1;
			router.push({ query: now });
		});
	}
	panelStart = null;
}
function tick(v, on) {
	go(
		(s) => {
			if (on) s.sel[panel.value].add(v);
			else s.sel[panel.value].delete(v);
			s.by = "";
		},
		{ replace: true }
	);
}
function clearPanel() {
	go((s) => (s.sel[panel.value] = new Set()), { replace: true });
}
const panelOptions = computed(() => {
	const k = panel.value;
	if (!k || !data.value) return [];
	const amounts = new Map();
	const all = new Set();
	for (const r of data.value.records) {
		if (r.y !== Y.value) continue;
		all.add(r[k]);
		if (inPeriod(r) && passes(r, st.value.sel, k))
			amounts.set(r[k], (amounts.get(r[k]) || 0) + r.b);
	}
	const chosen = st.value.sel[k];
	const term = panelQ.value.trim().toLowerCase();
	const order = ORDER[k];
	const list = [...all]
		.filter((v) =>
			term ? String(v).toLowerCase().includes(term) : amounts.get(v) || chosen.has(v)
		)
		.map((v) => ({ v, amount: amounts.get(v) || 0, on: chosen.has(v) }))
		.sort((a, b) =>
			order
				? order.indexOf(a.v) - order.indexOf(b.v)
				: b.on - a.on || b.amount - a.amount || String(a.v).localeCompare(String(b.v))
		)
		.slice(0, 200);
	// "Non State based" goes below every state, as in the tables.
	return nonStateLast(list);
});
function onKey(e) {
	if (e.key === "Escape" && panel.value) closePanel();
}
function onResize() {
	if (panel.value) placePanel();
}
onMounted(() => {
	document.addEventListener("keydown", onKey);
	window.addEventListener("resize", onResize);
	document.addEventListener("click", onDocClick);
});
onBeforeUnmount(() => {
	document.removeEventListener("keydown", onKey);
	window.removeEventListener("resize", onResize);
	document.removeEventListener("click", onDocClick);
});

// --- search over every facet ----------------------------------------------------------
const q = ref("");
const suggOpen = ref(false);
const suggIdx = ref(0);
const searchIndex = computed(() => {
	if (!data.value) return [];
	return SEARCH_KEYS.map((k) => [
		k,
		[...new Set(data.value.records.filter((r) => r.y === Y.value).map((r) => r[k]))],
	]);
});
const sugg = computed(() => {
	const term = q.value.trim().toLowerCase();
	if (term.length < 2) return [];
	const out = [];
	for (const [k, vals] of searchIndex.value) {
		const hits = vals
			.filter((v) => String(v).toLowerCase().includes(term))
			.sort(
				(a, b) =>
					String(b).toLowerCase().startsWith(term) -
					String(a).toLowerCase().startsWith(term)
			)
			.slice(0, 5);
		for (const v of hits) out.push({ k, v, i: out.length });
	}
	return out;
});
const suggGroups = computed(() => {
	const groups = [];
	for (const s of sugg.value) {
		const last = groups[groups.length - 1];
		if (last && last.k === s.k) last.items.push(s);
		else groups.push({ k: s.k, items: [s] });
	}
	return groups;
});
watch(q, () => (suggIdx.value = 0));
function onSearchKey(e) {
	const n = sugg.value.length;
	if (e.key === "ArrowDown" || e.key === "ArrowUp") {
		e.preventDefault();
		if (n) suggIdx.value = (suggIdx.value + (e.key === "ArrowDown" ? 1 : -1) + n) % n;
	} else if (e.key === "Enter" && n) {
		e.preventDefault();
		pick(suggIdx.value);
	} else if (e.key === "Escape") {
		suggOpen.value = false;
		e.target.blur();
	}
}
const toast = ref("");
let toastTimer = null;
function pick(i) {
	const s = sugg.value[i];
	if (!s) return;
	q.value = "";
	suggOpen.value = false;
	go((st2) => {
		st2.sel[s.k] = new Set([s.v]);
		st2.by = "";
		st2.sort = "";
		const any = data.value.records.some((r) => r.y === Y.value && passes(r, st2.sel));
		if (!any) {
			const had = FACET_KEYS.some((k) => k !== s.k && st2.sel[k].size);
			FACET_KEYS.forEach((k) => k !== s.k && (st2.sel[k] = new Set()));
			if (had) {
				toast.value = `Showing ${s.v}. The other filters didn't include it, so they were cleared.`;
				clearTimeout(toastTimer);
				toastTimer = setTimeout(() => (toast.value = ""), 5000);
			}
		}
	});
}
function onDocClick() {
	suggOpen.value = false;
}
</script>

<style scoped>
.ex {
	display: grid;
	gap: 0.9rem;
}
.ex-bar {
	display: flex;
	align-items: center;
	gap: 0.6rem 0.75rem;
	flex-wrap: wrap;
}
.ex-hint {
	font-size: 0.9375rem;
	color: var(--t-sub);
}
.ex-sp {
	flex: 1;
}
.ex-search {
	position: relative;
	flex: 0 1 20rem;
	min-width: 12rem;
}
.ex-search input {
	width: 100%;
	background: var(--t-field);
	border: 0;
	border-radius: 0.75rem;
	padding: 0.5rem 0.8rem 0.5rem 2.2rem;
	font-size: 0.9375rem;
	color: var(--t-ink);
	outline: none;
	min-height: 2.25rem;
}
.ex-search input:focus {
	background: var(--t-card);
	box-shadow: 0 0 0 4px var(--t-accent-soft);
}
.ex-search svg {
	position: absolute;
	left: 0.75rem;
	top: 50%;
	transform: translateY(-50%);
	color: var(--t-sub);
}
.ex-sugg {
	position: absolute;
	left: 0;
	right: 0;
	top: calc(100% + 0.5rem);
	background: var(--t-card);
	border-radius: 1.1rem;
	box-shadow: var(--t-sh-up);
	border: 1px solid var(--t-hair);
	max-height: 60vh;
	overflow-y: auto;
	padding: 0.4rem 0;
	z-index: 40;
	min-width: 18rem;
}
.ex-sugg .sg {
	padding: 0.6rem 1.1rem 0.25rem;
	font-size: 0.8125rem;
	font-weight: 600;
	color: var(--t-sub);
}
.ex-sugg .si {
	display: flex;
	gap: 0.6rem;
	padding: 0.5rem 1.1rem;
	cursor: pointer;
	color: var(--t-ink);
	font-size: 0.9375rem;
}
.ex-sugg .si.on,
.ex-sugg .si:hover {
	background: var(--t-field);
}
.ex-sugg .si small {
	margin-left: auto;
	color: var(--t-sub);
	white-space: nowrap;
}
/* number cards: count + label switch what's listed, the right part filters */
.ex-nums {
	position: sticky;
	top: -1rem;
	z-index: 15;
	margin: 0 -0.25rem;
	padding: 0.5rem 0.25rem;
	background: var(--t-glass);
	backdrop-filter: saturate(180%) blur(20px);
	-webkit-backdrop-filter: saturate(180%) blur(20px);
	border-bottom: 1px solid var(--t-hair);
	display: grid;
	/* Time fits its period; the other cards share the rest */
	grid-template-columns: max-content repeat(var(--n, 4), minmax(0, 1fr)) auto;
	gap: 0.75rem;
}
.ex-num {
	display: flex;
	background: var(--fill, var(--t-card));
	border: 1px solid var(--t-border);
	border-radius: 1rem;
	box-shadow: var(--t-sh);
	overflow: hidden;
}
.ex-num.on {
	border-color: var(--t-accent);
	box-shadow: 0 0 0 1px var(--t-accent), var(--t-sh);
}
.ex-num .nb {
	flex: 1;
	text-align: left;
	background: none;
	border: 0;
	padding: 0.4rem 0.75rem;
	cursor: pointer;
	min-height: 2.75rem;
	display: flex;
	align-items: baseline;
	gap: 0.4rem;
	white-space: nowrap;
	overflow: hidden;
}
.ex-num .nb:disabled {
	cursor: default;
	opacity: 0.5;
}
.ex-num.on .nb:disabled {
	opacity: 1;
}
.ex-num .nb:not(:disabled):hover .l {
	color: var(--t-accent);
}
.ex-num .v {
	font-size: 1.25rem;
	font-weight: 600;
	color: var(--t-ink);
}
.ex-num.on .v {
	color: var(--t-accent);
}
.ex-num .l {
	font-size: 0.9375rem;
	overflow: hidden;
	text-overflow: ellipsis;
}
/* The label fits its card at any width or zoom: it shrinks with the card
   (container units) and wraps to a second line before it would be cut off.
   The Time card sizes to its content, so it is left out. */
/* (phones scroll the cards sideways, so they keep their natural width) */
@media (min-width: 761px) {
	.ex-num:not(.ex-time) .nb {
		container-type: inline-size;
		min-width: 0;
		align-items: center;
	}
	.ex-num:not(.ex-time) .l {
		font-size: clamp(0.6875rem, 8cqi, 0.9375rem);
		line-height: 1.15;
		white-space: normal;
		overflow-wrap: anywhere;
		display: -webkit-box;
		-webkit-line-clamp: 2;
		-webkit-box-orient: vertical;
	}
}
.ex-num .nf {
	flex-shrink: 1;
	max-width: 55%;
	display: flex;
	align-items: center;
	gap: 0.3rem;
	border: 0;
	border-left: 1px solid var(--t-border);
	background: transparent;
	color: var(--t-accent);
	padding: 0 0.75rem;
	font-size: 0.875rem;
	cursor: pointer;
	color: var(--t-body);
}
.ex-num .nf:hover,
.ex-num .nf.act {
	background: var(--t-accent-soft);
	color: var(--t-accent);
}
.ex-num .nf.act {
	font-weight: 600;
}
.ex-num .nf .cl {
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.ex-num .nf svg,
.ex-num .nf .x {
	flex-shrink: 0;
}
.ex-clear {
	align-self: center;
	border: 1px solid var(--t-border);
	border-radius: 999px;
	background: var(--t-card);
	color: var(--t-accent);
	font-size: 0.875rem;
	font-weight: 600;
	padding: 0.4rem 0.875rem;
	cursor: pointer;
	white-space: nowrap;
}
.ex-clear:hover:not(:disabled) {
	background: var(--t-accent-soft);
}
.ex-clear:disabled {
	color: var(--t-sub);
	opacity: 0.6;
	cursor: default;
}
.ex-link {
	color: var(--t-accent);
}
.ex-link {
	border: 0;
	background: none;
	cursor: pointer;
	padding: 0;
	font-size: inherit;
}
.ex-sec {
	display: flex;
	align-items: center;
	gap: 0.6rem;
	flex-wrap: wrap;
	margin-top: 0.25rem;
}
.ex-sec h2 {
	font-size: 1.25rem;
	font-weight: 600;
	color: var(--t-ink);
	margin: 0;
	letter-spacing: -0.01em;
}
.ex-sec .cnt {
	color: var(--t-sub);
	font-size: 0.9375rem;
}
/* the Time card's period panel, under the number cards */
.ex-time .nf {
	max-width: none;
}
.ex-time .nf .cl {
	white-space: nowrap;
}
.ex-tbk {
	position: fixed;
	inset: 0;
	z-index: 70;
}
.ex-tp {
	position: fixed;
	z-index: 71;
	display: grid;
	gap: 0.75rem;
	padding: 1rem;
	background: var(--t-card);
	border: 1px solid var(--t-border);
	border-radius: 1.25rem;
	box-shadow: var(--t-sh-up);
	max-width: calc(100vw - 2rem);
}
.ex-tpr {
	display: flex;
	align-items: center;
	gap: 0.5rem;
	flex-wrap: wrap;
}
.ex-tpd {
	justify-self: end;
}
/* the year stands out: the same blue as a chosen option */
.tfss .ex-fy {
	background-color: var(--t-accent);
	color: var(--t-on-accent);
	border-color: var(--t-accent);
	font-weight: 600;
}
.ex-period {
	display: flex;
	align-items: center;
	gap: 0.4rem;
	flex-wrap: wrap;
}
.ex-ytd {
	font-size: 0.9375rem;
	color: var(--t-body);
	padding: 0 0.25rem;
	white-space: nowrap;
}
.ex-dash {
	color: var(--t-sub);
}
.ex-full {
	display: flex;
	align-items: center;
	gap: 0.35rem;
	font-size: 0.9375rem;
	color: var(--t-body);
	white-space: nowrap;
	cursor: pointer;
	margin-left: 0.25rem;
}
.ex-full input {
	appearance: auto;
	-webkit-appearance: checkbox;
	width: 1rem;
	height: 1rem;
	margin: 0;
	accent-color: var(--t-accent);
}
/* the current level, as a table: click a row to drill into it */
.ex-tbl {
	overflow-x: auto;
}
.ex-tbl table {
	width: 100%;
	border-collapse: collapse;
	font-size: 0.9375rem;
}
.ex-tbl th {
	font-size: 0.8125rem;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.05em;
	color: var(--t-sub);
	text-align: left;
	padding: 0.5rem 0.75rem;
	border-bottom: 1px solid var(--t-hair);
	white-space: nowrap;
}
.ex-tbl tfoot td {
	font-weight: 650;
	border-top: 1px solid var(--t-border);
	border-bottom: 0;
}
.ex-tbl td {
	padding: 0.4375rem 0.75rem;
	border-bottom: 1px solid var(--t-hair);
	color: var(--t-ink);
	white-space: nowrap;
}
.ex-tbl .r {
	text-align: right;
}
.ex-tbl .b {
	font-weight: 600;
}
.ex-tbl .mute {
	color: var(--t-sub);
	font-weight: 400;
}
/* Column widths follow the content: figures and the small grey column hug
   their values, and the name takes what is left, wrapping if it must. */
.ex-tbl td.r,
.ex-tbl th.r,
.ex-tbl td.mute {
	width: 1%;
}
.ex-tbl .name {
	white-space: normal;
	min-width: 10rem;
	overflow-wrap: anywhere;
}
.ex-tbl tr.click {
	cursor: pointer;
}
.ex-tbl tr.click:hover td {
	background: var(--t-accent-soft);
}
.ex-tbl .go {
	color: var(--t-accent);
}
.ib {
	display: inline-block;
	height: 0.3rem;
	border-radius: 999px;
	background: var(--t-accent);
	margin-right: 0.5rem;
	vertical-align: middle;
	opacity: 0.8;
}
.ex-more {
	justify-self: center;
}
.ex-empty {
	font-size: 0.9375rem;
}
/* filter panel: a dropdown under its card on computers, a bottom sheet on phones */
.ex-fbk {
	position: fixed;
	inset: 0;
	z-index: 60;
}
.ex-fp {
	position: fixed;
	z-index: 61;
	width: 24rem;
	max-height: min(30rem, 70vh);
	background: var(--t-card);
	border-radius: 1.25rem;
	box-shadow: var(--t-sh-up);
	border: 1px solid var(--t-hair);
	display: flex;
	flex-direction: column;
	overflow: hidden;
	font-family: var(--t-font);
}
.ex-fp .fh {
	display: flex;
	align-items: center;
	padding: 0.9rem 1.1rem 0.25rem;
}
.ex-fp .fh b {
	font-size: 1.0625rem;
	color: var(--t-ink);
}
.ex-fp .fh .ex-link {
	margin-left: auto;
}
.ex-fp > input {
	margin: 0.5rem 0.9rem;
	background: var(--t-field);
	border: 0;
	border-radius: 0.75rem;
	padding: 0.6rem 0.9rem;
	font-size: 0.9375rem;
	color: var(--t-ink);
	outline: none;
}
.ex-fp > input:focus {
	box-shadow: 0 0 0 4px var(--t-accent-soft);
}
.ex-fp .fl {
	overflow-y: auto;
	flex: 1;
	padding: 0.25rem 0 0.5rem;
	overscroll-behavior: contain;
}
.ex-fp .fl label {
	display: flex;
	gap: 0.75rem;
	align-items: center;
	padding: 0.55rem 1.1rem;
	font-size: 0.9375rem;
	color: var(--t-ink);
	cursor: pointer;
}
.ex-fp .fl label:hover {
	background: var(--t-field);
}
.ex-fp .fl label.z {
	color: var(--t-sub);
	cursor: default;
}
.ex-fp .fl label input {
	appearance: auto;
	-webkit-appearance: checkbox;
	background: none;
	border-radius: 0.25rem;
	width: 1.1rem;
	height: 1.1rem;
	margin: 0;
	padding: 0;
	accent-color: var(--t-accent);
	flex-shrink: 0;
}
.ex-fp .fl label small {
	margin-left: auto;
	color: var(--t-sub);
	font-size: 0.8125rem;
}
.ex-fp .fmore {
	padding: 0.6rem 1.1rem;
	font-size: 0.875rem;
	color: var(--t-sub);
}
.ex-fp .ff {
	display: flex;
	align-items: center;
	gap: 0.75rem;
	padding: 0.6rem 0.9rem;
	border-top: 1px solid var(--t-hair);
}
.ex-fp .ff span {
	flex: 1;
	font-size: 0.875rem;
	color: var(--t-sub);
}
.ex-toast {
	position: fixed;
	left: 50%;
	bottom: 2.5rem;
	transform: translateX(-50%);
	background: #1d1d1f;
	color: #fff;
	padding: 0.75rem 1.1rem;
	border-radius: 0.875rem;
	font-size: 0.9375rem;
	z-index: 70;
	max-width: calc(100vw - 2rem);
}
/* laptops: the number cards stay on one row and tighten instead of wrapping */
@media (max-width: 1400px) {
	.ex-nums {
		gap: 0.5rem;
	}
	.ex-num .nb {
		padding: 0.35rem 0.5rem;
		gap: 0.3rem;
	}
	.ex-num .v {
		font-size: 1.0625rem;
	}
	.ex-num .l {
		font-size: 0.875rem;
	}
	.ex-num .nf {
		padding: 0 0.5rem;
	}
	.ex-num .nf .fw {
		display: none;
	}
	.ex-clear {
		padding: 0.35rem 0.625rem;
		font-size: 0.8125rem;
	}
}
@media (max-width: 1100px) {
	.ex-num .l {
		font-size: 0.8125rem;
	}
}
@media (max-width: 760px) {
	/* the number cards scroll sideways here, so the period panel is a sheet */
	.ex-tp {
		top: auto !important;
		left: 0.75rem !important;
		right: 0.75rem;
		bottom: calc(4.5rem + env(safe-area-inset-bottom));
	}
	.ex-tbk {
		background: rgba(0, 0, 0, 0.3);
	}
	.ex-hint {
		display: none;
	}
	.ex-search {
		flex: 1 1 100%;
	}
	.ex-nums {
		grid-template-columns: none;
		grid-auto-flow: column;
		grid-auto-columns: max-content;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.ex-num .nf .fw {
		display: none;
	}
	.ex-clear {
		grid-column: auto;
	}
	.ex-tbl table {
		font-size: 0.9375rem;
	}
	.ex-tbl td,
	.ex-tbl th {
		padding: 0.5rem 0.625rem;
	}
	.ex-fp {
		left: 0 !important;
		right: 0;
		bottom: 0;
		top: auto !important;
		width: auto;
		max-height: 80vh !important;
		border-radius: 1.375rem 1.375rem 0 0;
	}
	.ex-fbk {
		background: rgba(0, 0, 0, 0.35);
	}
}
</style>
