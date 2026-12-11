<template>
	<div ref="rootRef" class="tfss ex">
		<ErrorMessage v-if="error" :message="errorMessage" />
		<div v-else-if="loading && !data" class="t-panel">
			<ReportSkeleton variant="dashboard" label="Loading budget and actuals…" />
		</div>
		<div v-else-if="data && !data.records.length" class="t-panel ex-empty">
			Nothing to show for {{ financialYear }}. Either no budget or actuals are recorded yet
			on the Operating Unit cards, or your access doesn't cover any of them.
		</div>
		<template v-else-if="data">
			<div class="ex-bar">
				<div class="t-seg" role="tablist" aria-label="Perspective">
					<button
						v-for="(p, key) in PERSPECTIVES"
						:key="key"
						role="tab"
						:aria-selected="st.persp === key"
						:class="{ on: st.persp === key }"
						@click="setPersp(key)"
					>
						{{ p.label }}
					</button>
				</div>
				<span class="ex-hint">{{ PERSPECTIVES[st.persp].hint }}</span>
				<span class="ex-sp" />
				<label class="ex-search" @click.stop>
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
							<template v-for="(g, gi) in suggGroups" :key="g.k">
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
				<select
					v-model.number="thruModel"
					class="t-select"
					aria-label="Year to date through"
				>
					<option v-for="m in thruOptions" :key="m" :value="m">
						Through {{ MONTHS[m] }}
					</option>
				</select>
			</div>

			<ExploreSummary
				:financial-year="financialYear"
				:years="data.years"
				:last-periods="data.lastPeriods"
				:records="filteredAll"
				:current="current"
				:adjustments="data.adjustments"
				:sel="st.sel"
				:level="level"
				:levels="levels"
				:thru="thru"
				:full-numbers="fullNumbers"
				:can-go-back="depth > 0"
				@narrow="narrow"
				@unset="unset"
				@back="router.back()"
			/>

			<div class="ex-nums" :style="{ '--n': levels.length }">
				<div v-for="k in levels" :key="k" class="ex-num" :class="{ on: level === k }">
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
				<button v-if="anyChosen" class="ex-clear" @click="clearAll">Clear filters</button>
			</div>

			<div v-if="!current.length" class="t-panel ex-empty">
				Nothing has all of these.
				<button class="ex-link" @click="clearAll">Clear all filters</button>
			</div>
			<div v-else-if="!level" class="t-panel ex-empty">
				This is a single line: one type of expense in one month at one place. The summary
				above is all there is.
			</div>
			<template v-else>
				<div class="ex-sec">
					<h2>{{ plural(level) }}</h2>
					<span class="cnt"
						>{{ results.length }}
						{{
							(results.length === 1
								? FACETS[level].label
								: plural(level)
							).toLowerCase()
						}}</span
					>
					<span class="ex-sp" />
					<select
						:value="st.sort"
						class="t-select"
						aria-label="Sort"
						@change="setSort($event.target.value)"
					>
						<option value="">Most budget</option>
						<option value="a">Most spent</option>
						<option value="u">Highest utilisation</option>
						<option value="n">{{ ORDER[level] ? "In order" : "A–Z" }}</option>
					</select>
				</div>
				<div class="ex-grid">
					<button
						v-for="r in results.slice(0, shown)"
						:key="r.v"
						class="t-card"
						@click="narrow(level, r.v)"
					>
						<span class="n">{{ r.v }}</span>
						<span v-if="r.sub" class="m">{{ r.sub }}</span>
						<span v-if="r.tops" class="tops">{{ r.tops }}</span>
						<span class="f">
							<span
								><b class="t-num">{{ fmt(r.b) }}</b> budget</span
							>
							<span
								><b class="t-num">{{ fmt(r.a) }}</b> spent</span
							>
							<span
								><b :class="`tone-${paceTone(r.util)}`">{{
									r.util == null ? "—" : r.util + "%"
								}}</b>
								used</span
							>
							<span v-if="r.nc"
								><b>{{ r.nc }}</b>
								{{
									(r.nc === 1 ? FACETS[next].label : plural(next)).toLowerCase()
								}}</span
							>
						</span>
						<span class="t-bar"
							><span
								:class="`bg-tone-${paceTone(r.util)}`"
								:style="{ width: Math.min(r.util || 0, 100) + '%' }"
						/></span>
					</button>
				</div>
				<button v-if="results.length > shown" class="t-btn ex-more" @click="shown += 60">
					Show more · {{ results.length - shown }} left
				</button>
			</template>
		</template>

		<Teleport to="body">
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
							:class="{ z: !o.amount && !o.on }"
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
								: "Amounts are budget so far"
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
import { call } from "@/data/decrypt";
import {
	FACETS,
	FACET_KEYS,
	MONTHS,
	ORDER,
	PERSPECTIVES,
	SEARCH_KEYS,
	decode,
	distinctCount,
	fmtAmount,
	groupBy,
	paceTone,
	passes,
	pickLevel,
	plural,
	queryFromState,
	stateFromQuery,
	sum,
	utilPct,
} from "@/data/explorerData";

const props = defineProps({
	financialYear: { type: String, default: "" },
	fullNumbers: { type: Boolean, default: false },
});

const route = useRoute();
const router = useRouter();
const fmt = (n) => fmtAmount(n, props.fullNumbers);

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
	if (!props.financialYear) return;
	const token = ++loadToken;
	loading.value = true;
	error.value = null;
	try {
		const payload = await call("budget_mis.api.dashboard_explorer.get_explorer_data", {
			financial_year: props.financialYear,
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
watch(() => props.financialYear, load, { immediate: true });

// --- state lives in the route query --------------------------------------------
const st = computed(() => stateFromQuery(route.query));
const levels = computed(() => PERSPECTIVES[st.value.persp].levels);
const Y = computed(() => (data.value ? data.value.years.length - 1 : 0));
const lastPeriod = computed(() => data.value?.lastPeriods?.[Y.value] || 0);
const thruOptions = computed(() => [...Array(lastPeriod.value || 12).keys()]);
const thru = computed(() => {
	const max = thruOptions.value.length - 1;
	return st.value.thru == null ? max : Math.min(st.value.thru, max);
});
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
	shown.value = 60;
	return router.push({ query });
}
// Narrowing changes the summary at the top: bring it into view.
const rootRef = ref(null);
const narrow = (k, v) =>
	go((s) => {
		s.sel[k] = new Set([v]);
		s.by = "";
		s.sort = "";
	})?.then(() => {
		const el = rootRef.value;
		if (el && el.getBoundingClientRect().top < 0)
			el.scrollIntoView({ block: "start", behavior: "smooth" });
	});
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
const setPersp = (p) =>
	go((s) => {
		s.persp = p;
		s.by = "";
	});
const setSort = (v) => go((s) => (s.sort = v), { replace: true });
const thruModel = computed({
	get: () => thru.value,
	set: (v) =>
		go((s) => (s.thru = v === thruOptions.value.length - 1 ? null : v), { replace: true }),
});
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
const current = computed(() =>
	filteredAll.value.filter((r) => r.y === Y.value && r.m <= thru.value)
);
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
const shown = ref(60);

const SUBLINE = { loc: "state", cc: "unit", unit: "ou", type: "sub", sub: "head" };
const results = computed(() => {
	const k = level.value;
	if (!k) return [];
	const nx = next.value;
	const rows = [...groupBy(current.value, k)].map(([v, rs]) => {
		const b = sum(rs, "b");
		const a = sum(rs, "a");
		let tops = "";
		let nc = 0;
		if (nx) {
			const t = new Map();
			for (const r of rs) t.set(r[nx], (t.get(r[nx]) || 0) + r.a);
			nc = t.size;
			tops = [...t]
				.sort((x, y) => y[1] - x[1])
				.slice(0, 3)
				.map((x) => x[0])
				.join(" · ");
		}
		const subKey = SUBLINE[k];
		const subs = subKey ? [...new Set(rs.map((r) => r[subKey]))] : [];
		return {
			v,
			b,
			a,
			util: utilPct(a, b),
			tops,
			nc,
			sub:
				subs.length === 1
					? subs[0]
					: subs.length
					? `${subs.length} ${plural(subKey).toLowerCase()}`
					: "",
		};
	});
	const order = ORDER[k];
	const s = st.value.sort;
	if (s === "n")
		rows.sort((x, y) =>
			order
				? order.indexOf(x.v) - order.indexOf(y.v)
				: String(x.v).localeCompare(String(y.v))
		);
	else if (s === "u") rows.sort((x, y) => (y.util ?? -1) - (x.util ?? -1));
	else if (s === "a") rows.sort((x, y) => y.a - x.a);
	else if (order) rows.sort((x, y) => order.indexOf(x.v) - order.indexOf(y.v));
	else rows.sort((x, y) => y.b - x.b || y.a - x.a);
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
		if (r.m <= thru.value && passes(r, st.value.sel, k))
			amounts.set(r[k], (amounts.get(r[k]) || 0) + r.b);
	}
	const chosen = st.value.sel[k];
	const term = panelQ.value.trim().toLowerCase();
	const order = ORDER[k];
	return [...all]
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
	font-size: 0.8125rem;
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
	grid-template-columns: repeat(var(--n, 4), minmax(0, 1fr)) auto;
	gap: 0.75rem;
}
.ex-num {
	display: flex;
	background: var(--t-card);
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
	font-size: 0.875rem;
	overflow: hidden;
	text-overflow: ellipsis;
}
.ex-num .nf {
	flex-shrink: 1;
	max-width: 55%;
	display: flex;
	align-items: center;
	gap: 0.3rem;
	border: 0;
	border-left: 1px solid var(--t-border);
	background: var(--t-field);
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
	border: 0;
	background: none;
	color: var(--t-sub);
	font-size: 0.875rem;
	cursor: pointer;
	white-space: nowrap;
}
.ex-clear:hover,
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
.ex-grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(17rem, 1fr));
	gap: 1rem;
}
.t-card .n {
	font-size: 1.0625rem;
	font-weight: 600;
	color: var(--t-ink);
	line-height: 1.25;
	overflow-wrap: anywhere;
}
.t-card .m {
	font-size: 0.875rem;
	color: var(--t-body);
}
.t-card .tops {
	font-size: 0.8125rem;
	color: var(--t-sub);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.t-card .f {
	display: flex;
	gap: 0.3rem 0.9rem;
	font-size: 0.8125rem;
	color: var(--t-sub);
	margin-top: auto;
	padding-top: 0.6rem;
	flex-wrap: wrap;
}
.t-card .f b {
	color: var(--t-ink);
	font-weight: 600;
}
.t-card .f b[class*="tone-"] {
	color: inherit;
}
.t-card .f b.tone-ok {
	color: var(--t-ok);
}
.t-card .f b.tone-slow {
	color: var(--t-slow);
}
.t-card .f b.tone-over {
	color: var(--t-over);
}
.t-card .t-bar {
	height: 0.375rem;
	margin-top: 0.3rem;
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
@container (max-width: 1000px) {
	.ex-nums {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
@media (max-width: 1000px) {
	.ex-nums {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.ex-clear {
		grid-column: 1 / -1;
		justify-self: end;
	}
}
@media (max-width: 760px) {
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
	.ex-grid {
		grid-template-columns: minmax(0, 1fr);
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
