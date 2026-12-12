<template>
	<section class="ex-sum">
		<!-- the page shows its period on the Time card; a record names what it covers -->
		<div v-if="staticRows" class="ex-line">{{ line }}</div>

		<!-- figures: one compact strip that wraps by itself. On the page each
		     opens its breakdown; in a record they are plain figures. -->
		<div class="ex-tiles fig">
			<component
				:is="staticRows ? 'div' : 'button'"
				v-for="t in stats"
				:key="t.id"
				class="ex-tile"
				:class="[t.g, { click: !staticRows }]"
				:title="staticRows ? null : `${t.l}: break this down`"
				@click="!staticRows && $emit('metric', t.id)"
			>
				<div class="v t-num">
					{{ t.v }}<span v-if="t.p" class="p">{{ t.p }}</span>
				</div>
				<div class="l">{{ t.l }} <span v-if="!staticRows" class="go">›</span></div>
				<div v-if="t.d" class="d">{{ t.d }}</div>
			</component>
		</div>

		<!-- the page puts its table here, right under the figures -->
		<slot />

		<!-- in a record: a breakdown you choose. The record is the end of the
		     drill, so its rows don't open anything. -->
		<div v-if="brk" class="ex-tbl">
			<h3>
				{{ plural(brk.k) }}
				<span class="cnt">{{ brk.rows.length }}</span>
			</h3>
			<div class="ex-by">
				<span class="ex-byh">Break down by</span>
				<div class="t-seg sm alt">
					<button
						v-for="(k, i) in brk.opts"
						:key="k"
						:class="[`c${(i % 2) + 1}`, { on: k === brk.k }]"
						@click="bp = k"
					>
						{{ FACETS[k].label }}
					</button>
				</div>
			</div>
			<div class="ex-scroll">
				<table>
					<thead>
						<tr>
							<th>{{ FACETS[brk.k].label }}</th>
							<th v-if="brk.sub">{{ FACETS[brk.sub].label }}</th>
							<th class="r">Budget</th>
							<th class="r">Actual</th>
							<th class="r">Utilisation</th>
							<th class="r">Variance</th>
							<th class="r">Share of spend</th>
							<th />
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="r in brkOpen ? brk.rows : brk.rows.slice(0, 15)"
							:key="r.v"
							:class="{ ns: r.v === NON_STATE, click: canDrill }"
							@click="canDrill && $emit('open', brk.k, r.v)"
						>
							<td class="b name" :title="r.v">{{ r.v }}</td>
							<td v-if="brk.sub" class="mute name">{{ r.sub }}</td>
							<td class="r t-num">{{ fmt(r.b) }}</td>
							<td class="r t-num">
								<span class="ib" :style="{ width: r.w + 'px' }" />{{ fmt(r.a) }}
							</td>
							<td class="r t-num">{{ pct(r.u) }}</td>
							<td class="r t-num">{{ signed(r.b - r.a) }}</td>
							<td class="r t-num">{{ r.share }}%</td>
							<td class="r"><span v-if="canDrill" class="go">›</span></td>
						</tr>
					</tbody>
					<tfoot>
						<tr>
							<td class="b">Total</td>
							<td v-if="brk.sub" />
							<td class="r t-num">{{ fmt(kpi.b) }}</td>
							<td class="r t-num">{{ fmt(kpi.a) }}</td>
							<td class="r t-num">{{ pct(kpi.util) }}</td>
							<td class="r t-num">{{ signed(kpi.b - kpi.a) }}</td>
							<td class="r t-num">100%</td>
							<td />
						</tr>
					</tfoot>
				</table>
			</div>
			<button v-if="brk.rows.length > 15" class="ex-link" @click="brkOpen = !brkOpen">
				{{ brkOpen ? "Show fewer" : `Show all ${brk.rows.length}` }}
			</button>
		</div>

		<!-- month by month -->
		<div class="ex-tbl">
			<h3>Month by month · {{ financialYear }}</h3>
			<div class="ex-scroll">
				<table>
					<thead>
						<tr>
							<th>Month</th>
							<th class="r">Budget</th>
							<th class="r">Actual</th>
							<th class="r">Utilisation</th>
							<th class="r">Variance</th>
							<th class="r">Cumulative</th>
						</tr>
					</thead>
					<tbody>
						<tr
							v-for="r in months"
							:key="r.m"
							:class="{ dim: r.out, click: !staticRows }"
							@click="!staticRows && $emit('open', 'month', MONTHS[r.m])"
						>
							<td class="b">{{ MONTHS[r.m] }}</td>
							<td class="r t-num">{{ fmt(r.b) }}</td>
							<td class="r t-num">
								<template v-if="r.posted">
									<span class="ib" :style="{ width: r.w + 'px' }" />{{
										fmt(r.a)
									}}
								</template>
								<span v-else class="mute">not posted</span>
							</td>
							<td class="r t-num">{{ r.posted ? pct(r.u) : "—" }}</td>
							<td class="r t-num">{{ r.posted ? signed(r.b - r.a) : "—" }}</td>
							<td class="r t-num">{{ r.posted ? pct(r.cu) : "—" }}</td>
						</tr>
					</tbody>
					<tfoot>
						<tr>
							<td class="b">
								{{
									period.mode === "ytd"
										? `To ${MONTHS[period.thru]}`
										: period.label
								}}
							</td>
							<td class="r t-num">{{ fmt(kpi.b) }}</td>
							<td class="r t-num">{{ fmt(kpi.a) }}</td>
							<td class="r t-num">{{ pct(kpi.util) }}</td>
							<td class="r t-num">{{ signed(kpi.b - kpi.a) }}</td>
							<td />
						</tr>
					</tfoot>
				</table>
			</div>
		</div>

		<!-- GL codes: the last level, actuals only -->
		<div v-if="glRows" class="ex-tbl">
			<h3>
				GL codes · actuals only
				<span v-if="glRows.length" class="cnt">{{ glRows.length }}</span>
			</h3>
			<p v-if="glLoading" class="ex-note">Loading GL codes…</p>
			<p v-else-if="glError" class="ex-note">Couldn't load the GL codes. Try again later.</p>
			<p v-else-if="!glRows.length" class="ex-note">No actuals posted to a GL code yet.</p>
			<template v-else>
				<div class="ex-scroll">
					<table>
						<thead>
							<tr>
								<th>GL code</th>
								<th>Type of expense</th>
								<th>Description</th>
								<th class="r">Budget</th>
								<th class="r">Actual</th>
							</tr>
						</thead>
						<tbody>
							<tr
								v-for="g in glOpen ? glRows : glRows.slice(0, 25)"
								:key="`${g.sequence_id}-${g.gl_code}`"
							>
								<td class="b">{{ g.gl_code }}</td>
								<td class="name">{{ typeBySeq.get(g.sequence_id) || "—" }}</td>
								<td class="name mute">{{ g.type_of_expense }}</td>
								<td class="r mute">—</td>
								<td class="r t-num">{{ fmt(g.total_posted_amt) }}</td>
							</tr>
						</tbody>
					</table>
				</div>
				<button v-if="glRows.length > 25" class="ex-link" @click="glOpen = !glOpen">
					{{ glOpen ? "Show fewer" : `Show all ${glRows.length}` }}
				</button>
			</template>
			<p class="ex-note">
				Budgets are set per type of expense, so a GL code has no budget of its own.
			</p>
		</div>
	</section>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { call } from "@/data/decrypt";
import {
	FACETS,
	MONTHS,
	ORDER,
	nonStateLast,
	NON_STATE,
	fmtAmount,
	groupBy,
	passes,
	plural,
	signedAmount,
	sum,
	utilPct,
} from "@/data/explorerData";

const props = defineProps({
	financialYear: { type: String, required: true },
	years: { type: Array, required: true },
	lastPeriods: { type: Array, required: true },
	// Records passing the filters, every year and month.
	records: { type: Array, required: true },
	// Records passing the filters, chosen year, months in the period.
	current: { type: Array, required: true },
	sel: { type: Object, required: true },
	level: { type: String, default: "" },
	// resolvePeriod(): { mode, from, thru, label }
	period: { type: Object, required: true },
	fullNumbers: { type: Boolean, default: false },
	// A record: the figures are plain, the GL codes cover every type of
	// expense in it, and a perspective's next level is listed.
	staticRows: { type: Boolean, default: false },
	// In a record: the facet the record is about, and the perspective to start on.
	recordKey: { type: String, default: "" },
	perspective: { type: String, default: "org" },
	// In a record: whether its rows drill one level more (the second click).
	canDrill: { type: Boolean, default: false },
});
defineEmits(["open", "metric"]);

const fmt = (n) => fmtAmount(n, props.fullNumbers);
const pct = (u) => (u == null ? "—" : `${u}%`);
const signed = (v) => signedAmount(v, props.fullNumbers);
const Y = computed(() => props.years.length - 1);
const one = (k) => (props.sel[k]?.size === 1 ? [...props.sel[k]][0] : null);
const BAR = 64; // widest inline bar, px

// The small-caps line above the tiles: year, period, and what's chosen.
const line = computed(() => {
	const parts = [props.financialYear, props.period.label];
	for (const k of Object.keys(FACETS)) {
		const n = props.sel[k]?.size;
		if (n === 1) parts.push(one(k));
		else if (n > 1) parts.push(`${n} ${FACETS[k].label.toLowerCase()}s`);
	}
	return parts.join(" · ");
});

const kpi = computed(() => {
	const { from, thru } = props.period;
	const b = sum(props.current, "b");
	const a = sum(props.current, "a");
	const year = props.records.filter((r) => r.y === Y.value);
	const annual = sum(year, "b");
	// Spent from April to the end of the period: the year-position figures.
	const aYtd = sum(
		year.filter((r) => r.m <= thru),
		"a"
	);
	let prev = null;
	const py = Y.value - 1;
	if (py >= 0 && (props.lastPeriods[py] || 0) > thru) {
		prev = sum(
			props.records.filter((r) => r.y === py && r.m >= from && r.m <= thru),
			"a"
		);
	}
	return { b, a, annual, aYtd, util: utilPct(a, b), prev };
});

// --- month by month ------------------------------------------------------------
const months = computed(() => {
	const B = new Array(12).fill(0);
	const A = new Array(12).fill(0);
	for (const r of props.records) {
		if (r.y !== Y.value) continue;
		B[r.m] += r.b;
		A[r.m] += r.a;
	}
	const posted = props.lastPeriods[Y.value] || 0;
	const mx = Math.max(1, ...A);
	let cb = 0;
	let ca = 0;
	return B.map((b, m) => {
		cb += b;
		ca += A[m];
		return {
			m,
			b,
			a: A[m],
			u: utilPct(A[m], b),
			cu: utilPct(ca, cb),
			posted: m < posted,
			out: m < props.period.from || m > props.period.thru,
			w: Math.round((Math.max(A[m], 0) / mx) * BAR),
		};
	});
});

// Two groups of figures. The first is the chosen period (the line above names
// it); the second is the whole financial year. Plain facts only: no pace,
// forecasts or "needed to finish" figures.
const stats = computed(() => {
	const { b, a, annual, aYtd, util } = kpi.value;
	// Three figures, each with its own share beside it.
	const out = [
		{ id: "b", l: "Budget", v: fmt(b), d: "For the period chosen" },
		{ id: "a", l: "Actual", v: fmt(a), p: pct(util), d: "Utilised of the budget" },
		{
			id: "annual",
			l: "Full year budget",
			v: fmt(annual),
			p: annual ? `${Math.round((aYtd / annual) * 100)}%` : "—",
			d: `Utilised: ${fmt(aYtd)} spent`,
		},
	];
	// Soft fills alternate so neighbouring cards are easy to tell apart.
	out.forEach((t, i) => (t.g = `c${(i % 2) + 1}`));
	return out;
});

// --- in a record: one perspective's next level ---------------------------------------
// Every facet that still splits here, as on a figure's breakdown; it starts on
// the next level of the page's perspective.
const BY = ["ou", "subou", "state", "head", "sub", "type", "month", "loc", "cc"];
const BRK_SUB = { subou: "ou", cc: "subou", sub: "head", type: "sub" };
const bp = ref("");
const brkOpen = ref(false);
const brk = computed(() => {
	if (!props.staticRows) return null;
	const splits = (k) =>
		k !== props.recordKey &&
		k !== "q" &&
		!one(k) &&
		new Set(props.current.map((r) => r[k])).size > 1;
	const opts = BY.filter(splits);
	if (!opts.length) return null;
	// A first-level record opens on the first option and its rows drill once
	// more; that second record opens on the final level, Type of Expense
	// (else the first split), and stops there.
	const first = !props.canDrill && splits("type") ? "type" : opts[0];
	const k = opts.includes(bp.value) ? bp.value : first && opts.includes(first) ? first : opts[0];
	const subKey = BRK_SUB[k] && !one(BRK_SUB[k]) ? BRK_SUB[k] : null;
	const spend = sum(props.current, "a") || 1;
	const rows = [...groupBy(props.current, k)].map(([v, rs]) => {
		const b = sum(rs, "b");
		const a = sum(rs, "a");
		const subs = subKey ? [...new Set(rs.map((r) => r[subKey]))] : [];
		return {
			v,
			b,
			a,
			u: utilPct(a, b),
			share: Math.round((a / spend) * 100),
			sub: subs.length === 1 ? subs[0] : subs.length ? `${subs.length}` : "",
		};
	});
	const order = ORDER[k];
	rows.sort(order ? (x, y) => order.indexOf(x.v) - order.indexOf(y.v) : (x, y) => y.a - x.a);
	nonStateLast(rows);
	const mx = Math.max(1, ...rows.map((r) => r.a));
	rows.forEach((r) => (r.w = Math.round((Math.max(r.a, 0) / mx) * BAR)));
	return { opts, k, sub: subKey, rows };
});

// --- GL codes: the last level ------------------------------------------------
// One type of expense chosen, or a record (every type in it).
const typeBySeq = computed(() => new Map(props.current.map((r) => [r.seq, r.type])));
const glRows = ref(null);
const glLoading = ref(false);
const glError = ref(false);
const glOpen = ref(false);
const glCache = new Map();
let glToken = 0;
const glKey = computed(() => {
	if (!props.staticRows && !one("type")) return "";
	// [entry, state] pairs: GL codes for exactly the slices on show.
	const entries = [...new Set(props.current.map((r) => `${r.entry}:${r.st}`))]
		.sort()
		.map((k) => k.split(":").map(Number));
	if (!entries.length) return "";
	const seqs = props.staticRows ? null : [...new Set(props.current.map((r) => r.seq))].sort();
	const { from, thru } = props.period;
	return JSON.stringify({ fy: props.financialYear, from, thru, seqs, entries });
});
watch(
	glKey,
	async (key) => {
		glOpen.value = false;
		glError.value = false;
		if (!key) {
			glRows.value = null;
			return;
		}
		if (glCache.has(key)) {
			glRows.value = glCache.get(key);
			return;
		}
		const { fy, from, thru, seqs, entries } = JSON.parse(key);
		const token = ++glToken;
		glRows.value = [];
		glLoading.value = true;
		try {
			const params = {
				financial_year: fy,
				entries: JSON.stringify(entries),
				from_period: from + 1,
				through_period: thru + 1,
			};
			if (seqs) params.sequence_ids = JSON.stringify(seqs);
			const rows = await call(
				"budget_mis.api.dashboard_explorer.get_explorer_gl_breakup",
				params
			);
			glCache.set(key, rows || []);
			if (token === glToken) glRows.value = rows || [];
		} catch (e) {
			if (token === glToken) {
				glRows.value = [];
				glError.value = true;
			}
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
	gap: 1rem;
}
.ex-line {
	font-size: 0.8125rem;
	font-weight: 600;
	letter-spacing: 0.06em;
	text-transform: uppercase;
	color: var(--t-sub);
	margin-top: 0.5rem;
}
/* figures: one compact joined strip; wraps by itself, last row fills */
.ex-tiles {
	display: flex;
	flex-wrap: wrap;
	gap: 1px;
	background: var(--t-border);
	border: 1px solid var(--t-border);
	border-radius: 0.875rem;
	overflow: hidden;
	box-shadow: var(--t-sh);
}
.ex-tile {
	flex: 1 1 7rem;
	background: var(--fill, var(--t-card));
	padding: 0.5rem 0.75rem;
	display: grid;
	gap: 0.05rem;
	align-content: start;
	text-align: left;
	border: 0;
	min-width: 0;
	font: inherit;
	color: inherit;
}
.ex-tile.click {
	cursor: pointer;
}
.ex-tile.click:hover {
	background: var(--t-accent-soft);
}
.ex-tile .v {
	font-size: 1.25rem;
	font-weight: 650;
	letter-spacing: -0.02em;
	color: var(--t-ink);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.ex-tile .l {
	font-size: 0.71875rem;
	text-transform: uppercase;
	letter-spacing: 0.04em;
	color: var(--t-sub);
}
.ex-tile .go {
	color: var(--t-accent);
}
.ex-tile .d {
	font-size: 0.78125rem;
	line-height: 1.3;
	color: var(--t-sub);
}
/* in a record: perspective tabs over the breakdown */
.ex-by {
	display: flex;
	align-items: center;
	gap: 0.75rem;
	flex-wrap: wrap;
	margin: 0.5rem 0;
}
.ex-by .t-seg {
	flex-wrap: wrap;
	overflow: visible;
}
.ex-byh {
	font-size: 0.8125rem;
	color: var(--t-sub);
}
/* data tables */
.ex-tbl h3 {
	font-size: 1.1875rem;
	font-weight: 650;
	color: var(--t-ink);
	margin: 0.5rem 0 0;
	padding-bottom: 0.4rem;
	border-bottom: 2px solid var(--t-accent);
	display: flex;
	align-items: baseline;
	gap: 0.5rem;
}
.ex-tbl h3 .cnt {
	font-weight: 400;
	font-size: 1rem;
	color: var(--t-sub);
}
.ex-scroll {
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
.ex-tbl td {
	padding: 0.4375rem 0.75rem;
	border-bottom: 1px solid var(--t-hair);
	color: var(--t-ink);
	white-space: nowrap;
}
.ex-tbl tfoot td {
	font-weight: 650;
	border-bottom: 0;
	border-top: 1px solid var(--t-border);
}
.ex-tbl .r {
	text-align: right;
}
.ex-tbl th.r {
	text-align: right;
}
.ex-tbl .b {
	font-weight: 600;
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
.ex-tbl .mute {
	color: var(--t-sub);
	font-weight: 400;
}
.ex-tbl tr.dim td {
	opacity: 0.45;
}
.ex-tbl tr.click {
	cursor: pointer;
}
.ex-tbl tr.click:hover td {
	background: var(--t-accent-soft);
}
/* inline bar before a figure, as in a run log */
.ib {
	display: inline-block;
	height: 0.3rem;
	border-radius: 999px;
	background: var(--t-accent);
	margin-right: 0.5rem;
	vertical-align: middle;
	opacity: 0.8;
}
.ex-note {
	font-size: 0.9375rem;
	color: var(--t-sub);
	margin: 0.4rem 0 0;
}
.ex-link {
	border: 0;
	background: none;
	cursor: pointer;
	padding: 0.4rem 0 0;
	font-size: 1rem;
	color: var(--t-accent);
}
/* wide screens: six cards have room, so the figures fill it */
@media (min-width: 1100px) {
	.ex-tile {
		padding: 0.75rem 1.125rem;
		gap: 0.15rem;
	}
	.ex-tile .v {
		font-size: 1.875rem;
	}
	.ex-tile .l {
		font-size: 0.8125rem;
	}
	.ex-tile .d {
		font-size: 0.9375rem;
	}
}
.ex-tile .v .p {
	margin-left: 0.5em;
	font-size: 0.75em;
	font-weight: 600;
	color: var(--t-sub);
}
@media (max-width: 760px) {
	/* three figures stack one under another */
	.ex-tile {
		flex-basis: 100%;
		padding: 0.5rem 0.75rem;
	}
	.ex-tile .v {
		font-size: 1.0625rem;
	}
	.ex-tbl table {
		font-size: 0.9375rem;
	}
	.ex-tbl td,
	.ex-tbl th {
		padding: 0.5rem 0.625rem;
	}
}
</style>
