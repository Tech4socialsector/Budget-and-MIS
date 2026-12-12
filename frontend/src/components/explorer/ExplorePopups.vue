<template>
	<!-- The popups: a figure's breakdown, or a record (everything about one
	row). A row opens its record straight away; a row inside a record opens
	that row's own record over it. Back returns; Close (or a click outside)
	leaves the page where it was, and Esc steps back. -->
	<Teleport to="body">
		<div v-if="top" class="tfss">
			<div class="xp-bk" @click="closeAll" />
			<div
				class="xp"
				:class="{ big: top.kind === 'record' }"
				role="dialog"
				:aria-label="title"
				tabindex="-1"
			>
				<div class="xp-h">
					<div v-if="top.kind === 'metric'" class="xp-crumbs">
						<span>{{ metricWhere }}</span>
					</div>
					<div class="xp-tt">
						<button v-if="stack.length > 1" class="xp-back" @click="back">
							‹ Back
						</button>
						<h2 v-if="top.kind !== 'record'">{{ title }}</h2>
						<span v-else class="xp-sp" />
						<button class="xp-x" aria-label="Close" @click="closeAll">✕</button>
					</div>
				</div>

				<div ref="bodyRef" class="xp-b">
					<!-- a figure, broken down by whatever is picked -->
					<template v-if="top.kind === 'metric'">
						<div class="xp-by">
							<span class="xp-byl">Break down by</span>
							<div class="t-seg sm alt">
								<button
									v-for="(o, i) in metric.opts"
									:key="o"
									:class="[`c${(i % 5) + 1}`, { on: o === top.k }]"
									@click="setBy(o)"
								>
									{{ FACETS[o].label }}
								</button>
							</div>
						</div>
						<div class="xp-tools">
							<h3>By {{ FACETS[top.k].label.toLowerCase() }}</h3>
							<span class="cnt">{{ metric.rows.length }}</span>
							<span class="xp-sp" />
							<SortSeg v-if="!ORDER[top.k]" v-model="top.sort" />
						</div>
						<div class="xp-tbl">
							<table>
								<thead>
									<tr>
										<th>{{ FACETS[top.k].label }}</th>
										<th
											v-for="(c, i) in metric.cols"
											:key="c"
											class="r"
											:class="{ lead: i === 0 }"
										>
											{{ COLS[c][0] }}
										</th>
										<th />
									</tr>
								</thead>
								<tbody>
									<tr
										v-for="x in metric.rows"
										:key="x.v"
										class="click"
										@click="openPath([...top.base, [top.k, x.v]])"
									>
										<td class="b name" :title="x.v">{{ x.v }}</td>
										<td
											v-for="(c, i) in metric.cols"
											:key="c"
											class="r t-num"
											:class="{ b: i === 0 }"
										>
											{{ COLS[c][1](x) }}
										</td>
										<td class="r"><span class="go">›</span></td>
									</tr>
								</tbody>
								<tfoot>
									<tr>
										<td class="b">Total</td>
										<td v-for="c in metric.cols" :key="c" class="r t-num b">
											{{ COLS[c][1](metric.total) }}
										</td>
										<td />
									</tr>
								</tfoot>
							</table>
						</div>
						<p class="xp-note">Click a row to open its record.</p>
					</template>

					<!-- a record: everything about the last level -->
					<template v-else-if="top.kind === 'record'">
						<div class="xp-rec">
							<div class="xp-crumbs">
								<template v-for="(p, i) in top.path" :key="i">
									<i v-if="i">›</i
									><span>{{ FACETS[p[0]].label }}: {{ p[1] }}</span>
								</template>
							</div>
							<h1>{{ title }}</h1>
							<p class="ctx">{{ record.context }}</p>
						</div>
						<ExploreSummary
							:financial-year="financialYear"
							:years="data.years"
							:last-periods="data.lastPeriods"
							:records="record.all"
							:current="record.current"
							:sel="record.sel"
							:period="period"
							:full-numbers="fullNumbers"
							:record-key="top.path[top.path.length - 1][0]"
							:perspective="perspective"
							static-rows
							@open="(k, v) => openPath([...top.path, [k, v]])"
						/>
					</template>
				</div>
			</div>
		</div>
	</Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import ExploreSummary from "@/components/explorer/ExploreSummary.vue";
import SortSeg from "@/components/explorer/SortSeg.vue";
import {
	FACETS,
	FACET_KEYS,
	ORDER,
	nonStateLast,
	distinctCount,
	fmtAmount,
	groupBy,
	passes,
	signedAmount,
	sum,
	utilPct,
} from "@/data/explorerData";

const props = defineProps({
	data: { type: Object, required: true },
	financialYear: { type: String, required: true },
	// The page's own filters: { facet: Set }.
	sel: { type: Object, required: true },
	// resolvePeriod(): { mode, from, thru, label }
	period: { type: Object, required: true },
	fullNumbers: { type: Boolean, default: false },
	// The page's perspective: a record starts its breakdown on it.
	perspective: { type: String, default: "org" },
});

const fmt = (n) => fmtAmount(n, props.fullNumbers);
const pct = (u) => (u == null ? "—" : `${u}%`);
const signed = (v) => signedAmount(v, props.fullNumbers);
const Y = computed(() => props.data.years.length - 1);

// --- the stack ------------------------------------------------------------------
const stack = ref([]);
const top = computed(() => stack.value[stack.value.length - 1] || null);
const bodyRef = ref(null);
function push(p) {
	stack.value.push(p);
	nextTick(() => bodyRef.value && (bodyRef.value.scrollTop = 0));
}
function back() {
	stack.value.pop();
}
function closeAll() {
	stack.value = [];
}

// --- what a path selects ---------------------------------------------------------
function selWith(path) {
	const s = Object.fromEntries(FACET_KEYS.map((k) => [k, new Set(props.sel[k])]));
	for (const [k, v] of path) s[k] = new Set([v]);
	return s;
}
const inPeriod = (r) => r.y === Y.value && r.m >= props.period.from && r.m <= props.period.thru;
function recsFor(path) {
	const s = selWith(path);
	return props.data.records.filter((r) => inPeriod(r) && passes(r, s));
}
// A row opens its record: everything about it, on one large popup.
function openPath(path) {
	push({ kind: "record", path });
}
function openMetric(metric, k) {
	push({ kind: "metric", metric, k, base: [], sort: "" });
}
defineExpose({ openPath, openMetric, closeAll });

// Months and quarters keep their own order; other facets sort by value or A–Z.
function sortRows(rows, k, sort, key) {
	const order = ORDER[k];
	if (sort === "n" || order)
		return rows.sort((x, y) =>
			order
				? order.indexOf(x.v) - order.indexOf(y.v)
				: String(x.v).localeCompare(String(y.v))
		);
	return nonStateLast(rows.sort(key));
}

const title = computed(() => {
	const t = top.value;
	if (!t) return "";
	if (t.kind === "metric") return METRICS[t.metric][0];
	return t.path[t.path.length - 1][1];
});

// --- a figure, broken down ---------------------------------------------------------
const METRICS = {
	b: ["Budget", ["b", "a", "u", "var"]],
	a: ["Actual", ["a", "b", "u", "var"]],
	u: ["Utilisation", ["u", "b", "a", "var"]],
	left: ["Left to spend", ["var", "b", "a", "u"]],
	annual: ["Full-year budget", ["annual", "aYtd", "used"]],
	used: ["Full-year budget used", ["used", "annual", "aYtd"]],
	unspent: ["Full-year budget unspent", ["unspent", "annual", "aYtd"]],
	yoy: ["Actual against last year, same months", ["prev", "a", "yoy"]],
};
const COLS = {
	b: ["Budget", (x) => fmt(x.b)],
	a: ["Actual", (x) => fmt(x.a)],
	u: ["Utilisation", (x) => pct(utilPct(x.a, x.b))],
	var: ["Variance", (x) => signed(x.b - x.a)],
	annual: ["Full-year budget", (x) => fmt(x.annual)],
	aYtd: ["Spent from April", (x) => fmt(x.aYtd)],
	used: ["Used", (x) => (x.annual ? `${Math.round((x.aYtd / x.annual) * 100)}%` : "—")],
	unspent: ["Unspent", (x) => signed(x.annual - x.aYtd)],
	yoy: ["Change", (x) => (x.prev ? `${x.yoy >= 0 ? "+" : ""}${x.yoy}%` : "—")],
	prev: ["Actual last year", (x) => (x.hasPrev ? fmt(x.prev) : "—")],
};
const KEY = {
	b: (x) => x.b,
	a: (x) => x.a,
	u: (x) => (x.b ? x.a / x.b : -1),
	var: (x) => x.b - x.a,
	annual: (x) => x.annual,
	used: (x) => (x.annual ? x.aYtd / x.annual : -1),
	unspent: (x) => x.annual - x.aYtd,
	prev: (x) => x.prev,
	yoy: (x) => (x.prev ? x.yoy : -1e9),
};
const metricWhere = computed(() => {
	const t = top.value;
	const where = t?.base?.length ? `${t.base.map((p) => p[1]).join(" › ")} · ` : "";
	return `${where}${props.financialYear} · ${props.period.label}`;
});
// What a figure can be broken down by: anything not fixed that still splits.
// Location and cost center come last: they are the longest lists.
const BY = ["ou", "subou", "state", "head", "sub", "type", "month", "loc", "cc"];
function setBy(k) {
	top.value.k = k;
	top.value.sort = "";
}
const metric = computed(() => {
	const t = top.value;
	if (!t || t.kind !== "metric") return null;
	const { from, thru } = props.period;
	const s = selWith(t.base);
	const scoped = recsFor(t.base);
	const opts = BY.filter(
		(k) => !t.base.some((p) => p[0] === k) && s[k].size !== 1 && distinctCount(scoped, k) > 1
	);
	const py = Y.value - 1;
	const hasPrev = py >= 0 && (props.data.lastPeriods[py] || 0) > thru;
	const year = props.data.records.filter((r) => r.y === Y.value && passes(r, s));
	const prevRecs = hasPrev
		? props.data.records.filter(
				(r) => r.y === py && r.m >= from && r.m <= thru && passes(r, s)
		  )
		: [];
	const gp = groupBy(prevRecs, t.k);
	const rows = [...groupBy(year, t.k)].map(([v, rs]) => {
		const cur = rs.filter((r) => r.m >= from && r.m <= thru);
		const b = sum(cur, "b");
		const a = sum(cur, "a");
		const annual = sum(rs, "b");
		const aYtd = sum(
			rs.filter((r) => r.m <= thru),
			"a"
		);
		const prev = sum(gp.get(v) || [], "a");
		return {
			v,
			b,
			a,
			annual,
			aYtd,
			prev,
			hasPrev,
			yoy: prev ? Math.round(((a - prev) / prev) * 100) : 0,
		};
	});
	const cols = METRICS[t.metric][1];
	const key = KEY[cols[0]];
	sortRows(rows, t.k, t.sort, (x, y) => key(y) - key(x));
	// Months outside the period have nothing to show.
	const shown =
		t.k === "month"
			? rows.filter((x) => {
					const m = ORDER.month.indexOf(x.v);
					return m >= from && m <= thru;
			  })
			: rows;
	const total = { v: "Total", hasPrev };
	for (const f of ["b", "a", "annual", "aYtd", "prev"]) total[f] = sum(shown, f);
	total.yoy = total.prev ? Math.round(((total.a - total.prev) / total.prev) * 100) : 0;
	return { cols, rows: shown, opts, total };
});

// --- a record ------------------------------------------------------------------------
const CONTEXT = ["ou", "subou", "state", "loc", "cc", "head", "sub", "type"];
const record = computed(() => {
	const t = top.value;
	if (!t || t.kind !== "record") return null;
	const s = selWith(t.path);
	const current = recsFor(t.path);
	const last = t.path[t.path.length - 1][0];
	const facts = CONTEXT.filter((k) => k !== last)
		.map((k) => [k, [...new Set(current.map((r) => r[k]))]])
		.filter(([, vs]) => vs.length === 1)
		.map(([k, vs]) => `${FACETS[k].label}: ${vs[0]}`);
	return {
		sel: s,
		current,
		all: props.data.records.filter((r) => passes(r, s)),
		context: [FACETS[last].label, ...facts].join(" · "),
	};
});

// A change of filters, year or period closes the popups.
watch(() => [props.sel, props.period.from, props.period.thru, props.financialYear], closeAll);
function onKey(e) {
	if (e.key === "Escape" && stack.value.length) {
		e.stopPropagation();
		back();
	}
}
onMounted(() => document.addEventListener("keydown", onKey));
onBeforeUnmount(() => document.removeEventListener("keydown", onKey));
// Keep the page behind still while a popup is open.
watch(
	() => stack.value.length > 0,
	(open) => document.documentElement.classList.toggle("xp-open", open)
);
onBeforeUnmount(() => document.documentElement.classList.remove("xp-open"));
</script>

<style scoped>
.xp-by {
	display: flex;
	align-items: center;
	gap: 0.625rem;
	flex-wrap: wrap;
	margin-bottom: 0.75rem;
}
.xp-byl {
	font-size: 0.8125rem;
	font-weight: 600;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	color: var(--t-sub);
}
.xp-by .t-seg {
	flex-wrap: wrap;
	overflow: visible;
}
.xp-bk {
	position: fixed;
	inset: 0;
	z-index: 60;
	background: rgba(0, 0, 0, 0.32);
}
.xp {
	position: fixed;
	z-index: 61;
	left: 50%;
	top: 5vh;
	transform: translateX(-50%);
	width: min(61rem, 94vw);
	max-height: 90vh;
	display: flex;
	flex-direction: column;
	background: var(--t-card);
	color: var(--t-body);
	border-radius: 1.25rem;
	box-shadow: 0 1.5rem 4rem rgba(0, 0, 0, 0.25);
	outline: none;
}
.xp.big {
	width: min(77.5rem, 96vw);
	top: 3vh;
	max-height: 94vh;
}
.xp-h {
	padding: 1.125rem 1.5rem 0.875rem;
	border-bottom: 1px solid var(--t-hair);
	display: grid;
	gap: 0.375rem;
}
.xp-crumbs {
	display: flex;
	flex-wrap: wrap;
	gap: 0.25rem 0.375rem;
	align-items: center;
	font-size: 0.9375rem;
	color: var(--t-sub);
}
.xp-crumbs button {
	border: 0;
	background: none;
	padding: 0;
	cursor: pointer;
	color: var(--t-accent);
	font: inherit;
}
.xp-crumbs i {
	font-style: normal;
}
.xp-tt {
	display: flex;
	align-items: center;
	gap: 0.75rem;
}
.xp-tt h2 {
	flex: 1;
	min-width: 0;
	margin: 0;
	font-size: 1.375rem;
	font-weight: 700;
	letter-spacing: -0.01em;
	color: var(--t-ink);
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.xp-sp {
	flex: 1;
}
.xp-back {
	border: 0;
	background: var(--t-field);
	border-radius: 999px;
	padding: 0.375rem 0.75rem;
	font-size: 0.9375rem;
	cursor: pointer;
	color: var(--t-ink);
	white-space: nowrap;
}
.xp-back:hover {
	background: var(--t-accent-soft);
	color: var(--t-accent);
}
.xp-x {
	flex-shrink: 0;
	width: 2rem;
	height: 2rem;
	border: 0;
	border-radius: 999px;
	background: var(--t-field);
	color: var(--t-sub);
	cursor: pointer;
	font-size: 0.875rem;
}
.xp-x:hover {
	color: var(--t-ink);
}
.xp-b {
	overflow: auto;
	padding: 1rem 1.5rem 1.5rem;
}
.xp.big .xp-b {
	padding-top: 0.375rem;
}
.xp-tools {
	display: flex;
	align-items: center;
	gap: 0.5rem;
	margin-bottom: 0.5rem;
}
.xp-tools h3 {
	margin: 0;
	font-size: 1.1875rem;
	font-weight: 650;
	color: var(--t-ink);
}
.xp-tools .cnt {
	color: var(--t-sub);
	font-size: 1rem;
}
.xp-tbl {
	overflow-x: auto;
}
.xp-tbl table {
	width: 100%;
	border-collapse: collapse;
	font-size: 1rem;
}
.xp-tbl th {
	font-size: 0.8125rem;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.05em;
	color: var(--t-sub);
	text-align: left;
	padding: 0.625rem 0.75rem;
	border-bottom: 1px solid var(--t-hair);
	white-space: nowrap;
}
.xp-tbl th.lead {
	color: var(--t-accent);
}
.xp-tbl tfoot td {
	font-weight: 650;
	border-top: 1px solid var(--t-border);
	border-bottom: 0;
}
.xp-tbl td {
	padding: 0.625rem 0.75rem;
	border-bottom: 1px solid var(--t-hair);
	color: var(--t-ink);
	white-space: nowrap;
}
.xp-tbl .r {
	text-align: right;
}
.xp-tbl .b {
	font-weight: 600;
}
.xp-tbl .mute {
	color: var(--t-sub);
	font-weight: 400;
}
.xp-tbl .name {
	max-width: 22rem;
	overflow: hidden;
	text-overflow: ellipsis;
}
.xp-tbl tr.click {
	cursor: pointer;
}
.xp-tbl tr.click:hover td {
	background: var(--t-accent-soft);
}
.xp-tbl .go {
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
.xp-note {
	font-size: 0.9375rem;
	color: var(--t-sub);
	margin: 0.5rem 0 0;
}
.xp-rec {
	display: grid;
	gap: 0.25rem;
	margin-bottom: 0.5rem;
}
.xp-rec h1 {
	margin: 0;
	font-size: 2rem;
	font-weight: 700;
	letter-spacing: -0.02em;
	color: var(--t-ink);
}
.xp-rec .ctx {
	margin: 0;
	font-size: 1.0625rem;
	color: var(--t-body);
}
@media (max-width: 760px) {
	.xp,
	.xp.big {
		left: 0;
		right: 0;
		bottom: 0;
		top: auto;
		transform: none;
		width: 100%;
		max-height: 92vh;
		border-radius: 1.25rem 1.25rem 0 0;
	}
	.xp.big {
		top: 0;
		max-height: 100vh;
		border-radius: 0;
	}
	.xp-h,
	.xp-b {
		padding-left: 1rem;
		padding-right: 1rem;
	}
	.xp-tbl table {
		font-size: 0.9375rem;
	}
	.xp-tbl td,
	.xp-tbl th {
		padding: 0.5rem 0.625rem;
	}
	.xp-rec h1 {
		font-size: 1.5rem;
	}
}
</style>

<style>
html.xp-open {
	overflow: hidden;
}
</style>
