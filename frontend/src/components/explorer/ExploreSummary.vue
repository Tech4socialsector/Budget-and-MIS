<template>
	<section class="t-panel ex-sum">
		<div class="ex-head">
			<div class="ex-head-t">
				<div class="ex-crumbs">
					<template v-if="chosen.length">
						<button
							v-for="c in chosen"
							:key="c.k"
							class="ex-crumb"
							:title="`Remove ${c.label} filter`"
							@click="$emit('unset', c.k)"
						>
							{{ c.label }}: {{ c.text }} <span aria-hidden="true">✕</span>
						</button>
					</template>
					<span v-else>{{ eyebrow }}</span>
				</div>
				<h2 class="ex-h1">{{ title }}</h2>
				<p class="ex-lede">
					{{ financialYear }}, April to {{ MONTHS[thru] }} ·
					<b class="t-num">{{ fmt(kpi.a) }}</b> spent of
					<b class="t-num">{{ fmt(kpi.b) }}</b> budgeted so far
				</p>
			</div>
			<button v-if="canGoBack" class="t-btn" @click="$emit('back')">‹ Back</button>
		</div>

		<div class="ex-kpis">
			<div class="ex-kpi">
				<div class="l">Budget YTD</div>
				<div class="v t-num">{{ fmt(kpi.b) }}</div>
				<div class="d t-num">{{ fmt(kpi.annual) }} for the year</div>
			</div>
			<div class="ex-kpi">
				<div class="l">Actual YTD</div>
				<div class="v t-num">{{ fmt(kpi.a) }}</div>
				<div class="d">
					<template v-if="kpi.yoy == null">No earlier year to compare</template>
					<template v-else>
						<span :class="kpi.yoy > 15 ? 'tone-over' : ''"
							>{{ kpi.yoy >= 0 ? "+" : "" }}{{ kpi.yoy }}%</span
						>
						on {{ years[years.length - 2] }}, same months
					</template>
				</div>
			</div>
			<div class="ex-kpi">
				<div class="l">Utilisation</div>
				<div class="v t-num" :class="`tone-${tone(kpi.util)}`">
					{{ kpi.util == null ? "—" : kpi.util + "%" }}
				</div>
				<div class="t-bar">
					<span
						:class="`bg-tone-${tone(kpi.util)}`"
						:style="{ width: Math.min(kpi.util || 0, 100) + '%' }"
					/>
				</div>
			</div>
			<div class="ex-kpi">
				<div class="l">{{ kpi.b - kpi.a >= 0 ? "Left to spend" : "Overspent" }}</div>
				<div class="v t-num" :class="kpi.b - kpi.a < 0 ? 'tone-over' : ''">
					{{ fmt(Math.abs(kpi.b - kpi.a)) }}
				</div>
				<div class="d">
					{{ kpi.annual ? Math.round((kpi.a / kpi.annual) * 100) : 0 }}% of the year's
					budget used
				</div>
			</div>
		</div>

		<div class="ex-charts">
			<div>
				<h3 class="t-title">Month by month, {{ financialYear }}</h3>
				<div class="ex-legend">
					<span><i class="sw" style="background: var(--t-budget)" />Budget</span>
					<span><i class="sw" style="background: var(--t-accent)" />Actual</span>
					<span><i class="sw line" />Cumulative utilisation</span>
					<span><i class="sw bg-tone-ok" />85–105% on track</span>
					<span><i class="sw bg-tone-slow" />slow</span>
					<span><i class="sw bg-tone-over" />over</span>
				</div>
				<div ref="figRef" class="ex-fig">
					<svg
						v-if="chart.w"
						:width="chart.w"
						:height="chart.h"
						role="img"
						aria-label="Budget and actual by month"
					>
						<g v-for="bar in chart.bars" :key="bar.i" :opacity="bar.dim ? 0.35 : 1">
							<rect
								:x="bar.x - bar.bw - 1"
								:y="bar.yb"
								:width="bar.bw"
								:height="bar.hb"
								rx="2"
								fill="var(--t-budget)"
							>
								<title>{{ MONTHS[bar.i] }} budget {{ fmt(bar.b) }}</title>
							</rect>
							<rect
								v-if="bar.posted"
								:x="bar.x + 1"
								:y="bar.ya"
								:width="bar.bw"
								:height="bar.ha"
								rx="2"
								fill="var(--t-accent)"
							>
								<title>{{ MONTHS[bar.i] }} actual {{ fmt(bar.a) }}</title>
							</rect>
							<text
								v-if="bar.label"
								:x="bar.x"
								:y="chart.h - 6"
								text-anchor="middle"
								class="ex-axis"
							>
								{{ MONTHS[bar.i] }}
							</text>
						</g>
						<polyline
							v-if="chart.line"
							:points="chart.line"
							fill="none"
							stroke="var(--t-ink)"
							stroke-width="1.6"
						/>
						<template v-if="chart.dot">
							<circle
								:cx="chart.dot.x"
								:cy="chart.dot.y"
								r="3.5"
								fill="var(--t-ink)"
							/>
							<text :x="chart.dot.tx" :y="chart.dot.y - 8" class="ex-axis ex-dot">
								{{ chart.dot.pct }}%
							</text>
						</template>
						<line
							:x1="8"
							:x2="chart.w - 8"
							:y1="chart.base"
							:y2="chart.base"
							stroke="var(--t-hair)"
						/>
					</svg>
				</div>
			</div>
			<div>
				<h3 class="t-title">Three years</h3>
				<p class="t-cap">Full-year budget and actual, same filters</p>
				<div class="ex-years">
					<div v-for="yr in threeYears" :key="yr.fy">
						<div class="ex-yl">
							<b>{{ yr.fy }}</b>
							<span class="t-num">{{ yr.note }}</span>
						</div>
						<div class="t-bar">
							<span :style="{ width: yr.bw + '%', background: 'var(--t-budget)' }" />
						</div>
						<div class="t-bar">
							<span :style="{ width: yr.aw + '%', background: 'var(--t-accent)' }" />
						</div>
					</div>
				</div>
			</div>
		</div>

		<div v-if="adjustments" class="ex-adj">
			<h3 class="t-title">Monthly adjustments</h3>
			<p class="t-cap">
				{{ adj.count }} {{ adj.count === 1 ? "entry" : "entries" }}, net
				{{ signed(adj.total) }}. Shown for reference: as in the reports, they are not added
				to the actuals above. Visible to System Managers only.
			</p>
			<div class="ex-scroll">
				<table>
					<thead>
						<tr>
							<th />
							<th v-for="m in thru + 1" :key="m">{{ MONTHS[m - 1] }}</th>
						</tr>
					</thead>
					<tbody>
						<tr>
							<th>Net</th>
							<td
								v-for="m in thru + 1"
								:key="m"
								:class="adj.net[m - 1] < 0 ? 'tone-over' : ''"
							>
								{{ signed(adj.net[m - 1]) }}
							</td>
						</tr>
						<tr>
							<th>Entries</th>
							<td v-for="m in thru + 1" :key="m">{{ adj.cnt[m - 1] || "–" }}</td>
						</tr>
					</tbody>
				</table>
			</div>
		</div>

		<div v-if="breakups.length || glRows" class="ex-brks">
			<div v-for="b in breakups" :key="b.k">
				<h3 class="t-title">By {{ FACETS[b.k].label.toLowerCase() }}</h3>
				<button
					v-for="r in b.rows"
					:key="r.v"
					class="ex-brow"
					@click="$emit('narrow', b.k, r.v)"
				>
					<span class="n" :title="r.v">{{ r.v }}</span>
					<span class="a t-num">
						{{ fmt(r.a) }} ·
						<b :class="`tone-${tone(r.util)}`">{{
							r.util == null ? "—" : r.util + "%"
						}}</b>
					</span>
					<span class="t-bar"
						><span
							:class="`bg-tone-${tone(r.util)}`"
							:style="{ width: Math.min(r.util || 0, 100) + '%' }"
					/></span>
				</button>
			</div>
			<div v-if="glRows">
				<h3 class="t-title">GL codes (actuals)</h3>
				<p v-if="glLoading" class="t-cap">Loading GL codes…</p>
				<p v-else-if="!glRows.length" class="t-cap">No actuals posted to a GL code yet.</p>
				<div v-for="g in glRows" :key="g.gl_code" class="ex-brow static">
					<span class="n" :title="g.type_of_expense"
						>GL {{ g.gl_code }} · {{ g.type_of_expense }}</span
					>
					<span class="a t-num">{{ fmt(g.total_posted_amt) }} actual · budget —</span>
				</div>
				<p class="t-cap ex-note">
					The last level, actuals only, as in the drill-down. Budgets are set per type of
					expense, so a GL code has no budget of its own.
				</p>
			</div>
		</div>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { call } from "@/data/decrypt";
import {
	BREAKUP_KEYS,
	FACETS,
	MONTHS,
	fmtAmount,
	groupBy,
	paceTone,
	passes,
	sum,
	utilPct,
} from "@/data/explorerData";

const props = defineProps({
	financialYear: { type: String, required: true },
	years: { type: Array, required: true },
	lastPeriods: { type: Array, required: true },
	// Records passing the filters, every year and month.
	records: { type: Array, required: true },
	// Records passing the filters, chosen year, April to `thru`.
	current: { type: Array, required: true },
	adjustments: { type: Array, default: null },
	sel: { type: Object, required: true },
	level: { type: String, default: "" },
	levels: { type: Array, required: true },
	thru: { type: Number, required: true },
	fullNumbers: { type: Boolean, default: false },
	canGoBack: { type: Boolean, default: false },
});
defineEmits(["narrow", "unset", "back"]);

const fmt = (n) => fmtAmount(n, props.fullNumbers);
const tone = paceTone;
const signed = (v) => (v ? `${v > 0 ? "+" : "−"}${fmt(Math.abs(v))}` : "–");
const Y = computed(() => props.years.length - 1);

const one = (k) => (props.sel[k]?.size === 1 ? [...props.sel[k]][0] : null);
const chosen = computed(() =>
	Object.keys(FACETS)
		.filter((k) => props.sel[k]?.size)
		.map((k) => ({
			k,
			label: FACETS[k].label,
			text: props.sel[k].size === 1 ? one(k) : `${props.sel[k].size} chosen`,
		}))
);
const singles = computed(() => {
	const rest = Object.keys(FACETS).filter((k) => !props.levels.includes(k));
	return [...props.levels]
		.reverse()
		.concat(rest)
		.filter((k) => one(k));
});
const title = computed(() => (singles.value.length ? one(singles.value[0]) : "Whole foundation"));
const eyebrow = "All Operating Units on the dashboard";

const kpi = computed(() => {
	const b = sum(props.current, "b");
	const a = sum(props.current, "a");
	const annual = sum(
		props.records.filter((r) => r.y === Y.value),
		"b"
	);
	let yoy = null;
	const py = Y.value - 1;
	if (py >= 0 && (props.lastPeriods[py] || 0) > props.thru) {
		const prev = sum(
			props.records.filter((r) => r.y === py && r.m <= props.thru),
			"a"
		);
		if (prev) yoy = Math.round(((a - prev) / prev) * 100);
	}
	return { b, a, annual, util: utilPct(a, b), yoy };
});

// --- month chart -----------------------------------------------------------
const figRef = ref(null);
const size = reactive({ w: 0, h: 0 });
let ro = null;
onMounted(() => {
	ro = new ResizeObserver(([e]) => {
		size.w = Math.round(e.contentRect.width);
		size.h = Math.round(e.contentRect.height);
	});
	if (figRef.value) ro.observe(figRef.value);
});
onBeforeUnmount(() => ro?.disconnect());

const chart = computed(() => {
	const W = size.w;
	const H = size.h || 230;
	if (!W) return { w: 0 };
	const B = new Array(12).fill(0);
	const A = new Array(12).fill(0);
	for (const r of props.records) {
		if (r.y !== Y.value) continue;
		B[r.m] += r.b;
		A[r.m] += r.a;
	}
	const posted = props.lastPeriods[Y.value] || 0;
	const m = { l: 8, r: 8, t: 14, b: 22 };
	const iw = W - m.l - m.r;
	const ih = H - m.t - m.b;
	const mx = Math.max(...B, ...A, 1) * 1.08;
	const cw = iw / 12;
	const bw = Math.max(3, cw * 0.34);
	const base = m.t + ih;
	const bars = [];
	const pts = [];
	let cb = 0;
	let ca = 0;
	for (let i = 0; i < 12; i++) {
		const x = m.l + i * cw + cw / 2;
		const hb = (B[i] / mx) * ih;
		const ha = (Math.max(A[i], 0) / mx) * ih;
		bars.push({
			i,
			x,
			bw,
			b: B[i],
			a: A[i],
			hb,
			ha,
			yb: base - hb,
			ya: base - ha,
			posted: i < posted,
			dim: i > props.thru,
			label: W >= 520 || i % 2 === 0,
		});
		cb += B[i];
		ca += A[i];
		if (i < posted && i <= props.thru) pts.push([x, cb ? ca / cb : 0]);
	}
	const um = Math.max(1.2, ...pts.map((p) => p[1]));
	const yOf = (u) => base - (u / um) * ih;
	const last = pts[pts.length - 1];
	return {
		w: W,
		h: H,
		base,
		bars,
		line: pts.length > 1 ? pts.map(([x, u]) => `${x},${yOf(u)}`).join(" ") : "",
		dot: last
			? {
					x: last[0],
					y: yOf(last[1]),
					tx: Math.min(last[0] + 6, W - 44),
					pct: Math.round(last[1] * 100),
			  }
			: null,
	};
});

// --- three years -----------------------------------------------------------
const threeYears = computed(() => {
	const tot = props.years.map((fy, y) => {
		const rs = props.records.filter((r) => r.y === y);
		return { fy, b: sum(rs, "b"), a: sum(rs, "a"), last: props.lastPeriods[y] || 0 };
	});
	const mx = Math.max(1, ...tot.map((t) => Math.max(t.b, t.a)));
	return tot.map((t) => ({
		fy: t.fy,
		bw: (t.b / mx) * 100,
		aw: (t.a / mx) * 100,
		note: !t.last
			? `${fmt(t.b)} budget · actuals not synced`
			: `${fmt(t.a)} of ${fmt(t.b)}${
					t.last < 12 ? ` · actual to ${MONTHS[t.last - 1]}` : ""
			  }`,
	}));
});

// --- adjustments -----------------------------------------------------------
const adj = computed(() => {
	const net = new Array(12).fill(0);
	const cnt = new Array(12).fill(0);
	let count = 0;
	for (const x of props.adjustments || []) {
		if (x.m > props.thru || !passes(x, props.sel)) continue;
		net[x.m] += x.amount;
		cnt[x.m] += 1;
		count += 1;
	}
	return { net, cnt, count, total: net.reduce((s, v) => s + v, 0) };
});

// --- breakups ----------------------------------------------------------------
const breakups = computed(() =>
	BREAKUP_KEYS.filter((k) => !one(k) && k !== props.level)
		.slice(0, 3)
		.map((k) => ({
			k,
			rows: [...groupBy(props.current, k)]
				.map(([v, rs]) => {
					const b = sum(rs, "b");
					const a = sum(rs, "a");
					return { v, b, a, util: utilPct(a, b) };
				})
				.sort((x, y) => y.a - x.a || y.b - x.b)
				.slice(0, 5),
		}))
		.filter((b) => b.rows.length > 1)
);

// --- GL codes: the last level under one type of expense ----------------------
const glRows = ref(null);
const glLoading = ref(false);
const glCache = new Map();
let glToken = 0;
const glKey = computed(() => {
	if (!one("type")) return "";
	const seqs = [...new Set(props.current.map((r) => r.seq))].sort();
	const entries = [...new Set(props.current.map((r) => r.entry))].sort((a, b) => a - b);
	if (!seqs.length || !entries.length) return "";
	return JSON.stringify({ fy: props.financialYear, thru: props.thru, seqs, entries });
});
watch(
	glKey,
	async (key) => {
		if (!key) {
			glRows.value = null;
			return;
		}
		if (glCache.has(key)) {
			glRows.value = glCache.get(key);
			return;
		}
		const { fy, thru, seqs, entries } = JSON.parse(key);
		const token = ++glToken;
		glRows.value = [];
		glLoading.value = true;
		try {
			const parts = await Promise.all(
				seqs.map((seq) =>
					call("budget_mis.api.dashboard_explorer.get_explorer_gl_breakup", {
						financial_year: fy,
						sequence_id: seq,
						through_period: thru + 1,
						entries: JSON.stringify(entries),
					})
				)
			);
			const merged = new Map();
			for (const row of parts.flat()) {
				const prev = merged.get(row.gl_code);
				if (prev) prev.total_posted_amt += row.total_posted_amt;
				else merged.set(row.gl_code, { ...row });
			}
			const rows = [...merged.values()].sort(
				(a, b) => Math.abs(b.total_posted_amt) - Math.abs(a.total_posted_amt)
			);
			glCache.set(key, rows);
			if (token === glToken) glRows.value = rows;
		} catch (e) {
			if (token === glToken) glRows.value = [];
		} finally {
			if (token === glToken) glLoading.value = false;
		}
	},
	{ immediate: true }
);
</script>

<style scoped>
.ex-sum {
	display: grid;
	gap: 1.1rem;
}
.ex-head {
	display: flex;
	flex-wrap: wrap;
	align-items: flex-start;
	gap: 0.5rem 1rem;
}
.ex-head-t {
	flex: 1 1 20rem;
}
.ex-crumbs {
	display: flex;
	flex-wrap: wrap;
	gap: 0.25rem;
	font-size: 0.8125rem;
	color: var(--t-sub);
}
.ex-crumb {
	border: 0;
	background: var(--t-field);
	border-radius: 999px;
	padding: 0.2rem 0.65rem;
	font-size: 0.8125rem;
	cursor: pointer;
	color: var(--t-ink);
}
.ex-crumb:hover {
	background: var(--t-accent-soft);
	color: var(--t-accent);
}
.ex-h1 {
	font-size: clamp(1.5rem, 2.6vw, 2rem);
	line-height: 1.1;
	font-weight: 700;
	letter-spacing: -0.02em;
	color: var(--t-ink);
	margin: 0.35rem 0 0.15rem;
	text-wrap: balance;
	overflow-wrap: anywhere;
}
.ex-lede {
	margin: 0;
	font-size: 0.9375rem;
}
.ex-lede b {
	color: var(--t-ink);
	font-weight: 600;
}
.ex-kpis {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 0.625rem;
}
.ex-kpi {
	background: var(--t-field);
	border-radius: 0.875rem;
	padding: 0.6rem 0.875rem;
	display: grid;
	gap: 0.15rem;
	align-content: start;
}
.ex-kpi .l {
	font-size: 0.8125rem;
	color: var(--t-sub);
}
.ex-kpi .v {
	font-size: clamp(1.15rem, 1.8vw, 1.5rem);
	font-weight: 650;
	color: var(--t-ink);
	letter-spacing: -0.02em;
}
.ex-kpi .d {
	font-size: 0.8125rem;
}
.ex-charts {
	display: grid;
	grid-template-columns: minmax(0, 1.7fr) minmax(0, 1fr);
	gap: 1.25rem;
}
.ex-legend {
	display: flex;
	flex-wrap: wrap;
	gap: 0.25rem 0.9rem;
	font-size: 0.8125rem;
	color: var(--t-sub);
}
.ex-legend .sw {
	display: inline-block;
	width: 0.625rem;
	height: 0.625rem;
	border-radius: 3px;
	margin-right: 0.3rem;
	vertical-align: -1px;
}
.ex-legend .sw.line {
	height: 2px;
	vertical-align: 3px;
	background: var(--t-ink);
}
.ex-fig {
	position: relative;
	height: 14rem;
	margin-top: 0.25rem;
}
.ex-fig svg {
	position: absolute;
	inset: 0;
}
.ex-axis {
	font-size: 12px;
	fill: var(--t-sub);
	paint-order: stroke;
	stroke: var(--t-card);
	stroke-width: 3px;
}
.ex-dot {
	fill: var(--t-ink);
	font-weight: 600;
}
.ex-years {
	display: grid;
	gap: 0.75rem;
}
.ex-years .t-bar {
	margin-top: 0.25rem;
}
.ex-yl {
	display: flex;
	justify-content: space-between;
	gap: 0.5rem;
	font-size: 0.8125rem;
	color: var(--t-sub);
}
.ex-yl b {
	color: var(--t-ink);
}
.ex-scroll {
	overflow-x: auto;
}
.ex-adj table {
	border-collapse: collapse;
	width: 100%;
	font-size: 0.8125rem;
	font-variant-numeric: tabular-nums;
}
.ex-adj th,
.ex-adj td {
	padding: 0.35rem 0.5rem;
	text-align: right;
	white-space: nowrap;
	border-bottom: 1px solid var(--t-hair);
	color: var(--t-ink);
}
.ex-adj thead th,
.ex-adj tbody th {
	color: var(--t-sub);
	font-weight: 500;
}
.ex-adj tbody th {
	text-align: left;
}
.ex-brks {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr));
	gap: 1.25rem;
	border-top: 1px solid var(--t-hair);
	padding-top: 1rem;
}
.ex-brow {
	display: grid;
	grid-template-columns: minmax(0, 1fr) auto;
	gap: 0.15rem 0.6rem;
	width: calc(100% + 1rem);
	margin: 0 -0.5rem;
	padding: 0.35rem 0.5rem;
	border: 0;
	background: none;
	border-radius: 0.6rem;
	text-align: left;
	cursor: pointer;
}
.ex-brow:hover {
	background: var(--t-accent-soft);
}
.ex-brow.static {
	cursor: default;
}
.ex-brow.static:hover {
	background: none;
}
.ex-brow .n {
	font-size: 0.875rem;
	color: var(--t-ink);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.ex-brow .a {
	font-size: 0.8125rem;
}
.ex-brow .t-bar {
	grid-column: 1 / -1;
	height: 0.375rem;
}
.ex-note {
	margin-top: 0.4rem;
}
@media (max-width: 760px) {
	.ex-kpis {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.ex-charts {
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
