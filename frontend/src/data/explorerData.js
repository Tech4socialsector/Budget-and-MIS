// Explore tab: turns budget_mis.api.dashboard_explorer.get_explorer_data's
// compact payload into flat records, and the filter / level / grouping
// rules the tab uses. No Vue here, so it stays easy to reason about.
//
// One record = one card entry (Operating Unit card x Unit x Cost Center x
// Location) x one expense item x one year x one month, with budget (b) and
// actual (a). Every facet is a plain field on the record, so filters on
// different facets always combine correctly.

export const MONTHS = [
	"Apr",
	"May",
	"Jun",
	"Jul",
	"Aug",
	"Sep",
	"Oct",
	"Nov",
	"Dec",
	"Jan",
	"Feb",
	"Mar",
];
export const QUARTERS = ["Q1", "Q2", "Q3", "Q4"];

export const FACETS = {
	ou: { label: "Operating Unit" },
	unit: { label: "Unit" },
	subou: { label: "Sub Operating Unit" },
	state: { label: "State" },
	loc: { label: "Location" },
	cc: { label: "Cost Center" },
	head: { label: "Head" },
	sub: { label: "Sub Head" },
	type: { label: "Type of Expense", plural: "Types of Expense" },
	q: { label: "Quarter" },
	month: { label: "Month" },
};
export const FACET_KEYS = Object.keys(FACETS);
export const plural = (k) => FACETS[k].plural || `${FACETS[k].label}s`;

// Facets in an order of their own (shown in that order, not by amount).
export const ORDER = { month: MONTHS, q: QUARTERS };

export const PERSPECTIVES = {
	org: {
		label: "Organisation",
		levels: ["ou", "subou", "state", "loc", "cc"],
		hint: "Operating Unit → Sub Operating Unit → State → Location → Cost Center",
	},
	geo: {
		label: "Geography",
		levels: ["state", "loc", "subou", "cc"],
		hint: "State → Location → Sub Operating Unit → Cost Center",
	},
	exp: {
		label: "Programme expense",
		levels: ["head", "sub", "type", "subou"],
		hint: "Head → Sub Head → Type of Expense → Sub Operating Unit",
	},
	time: {
		label: "Time",
		levels: ["q", "month", "sub", "type"],
		hint: "Quarter → Month → Sub Head → Type of Expense",
	},
};

// Facets that the search box and the summary breakups cover. Months and
// quarters are reached through the Time perspective instead.
export const SEARCH_KEYS = ["ou", "subou", "loc", "cc", "state", "head", "sub", "type"];
export const BREAKUP_KEYS = ["subou", "state", "sub", "type", "loc", "cc"];

const tidy = (s) =>
	String(s ?? "")
		.replace(/\s+/g, " ")
		.trim();

// States are Monthly MIS's (its state tables); the server's last state is
// the bucket for spend those tables don't split by state.
export const NON_STATE = "Non State based";
// After sorting: "Non State based" always comes below every state.
export const nonStateLast = (rows) => {
	const i = rows.findIndex((r) => r.v === NON_STATE);
	if (i >= 0) rows.push(...rows.splice(i, 1));
	return rows;
};

export function decode(payload) {
	const p = payload || {};
	const entries = (p.entries || []).map(([ou, unit, cc, loc]) => ({
		ou: tidy(ou),
		unit: tidy(unit),
		cc: tidy(cc),
		loc: tidy(loc),
	}));
	const states = (p.states || []).map(tidy);
	// A row's state index also carries its sub operating unit (Monthly MIS's
	// breakup table): index = state * subs.length + sub. "" = none.
	const subs = (p.sub_ous || p.subOus || [""]).map(tidy);
	const nSub = subs.length || 1;
	const items = (p.items || []).map(([head, sub, type, seq]) => ({
		head: tidy(head),
		sub: tidy(sub),
		type: tidy(type),
		seq,
	}));
	const records = [];
	for (const [e, s, i, y, m, b, a] of p.rows || []) {
		const en = entries[e];
		const it = items[i];
		if (!en || !it) continue;
		records.push({
			...en,
			...it,
			state: states[Math.floor(s / nSub)] || NON_STATE,
			subou: subs[s % nSub] || en.ou,
			entry: e,
			st: s,
			y,
			m,
			q: QUARTERS[Math.floor(m / 3)],
			month: MONTHS[m],
			b,
			a,
		});
	}
	return {
		years: p.years || [],
		lastPeriods: p.lastPeriods || p.last_periods || [],
		records,
	};
}

// sel: { facetKey: Set of chosen values }. A record passes when, for every
// facet with something chosen, its value is one of the chosen ones.
// `except` skips one facet (a filter panel's own counts ignore its facet).
export function passes(r, sel, except) {
	for (const k of FACET_KEYS) {
		if (k === except) continue;
		const s = sel[k];
		if (s && s.size && !s.has(r[k])) return false;
	}
	return true;
}

export const sum = (rs, f) => rs.reduce((t, r) => t + (r[f] || 0), 0);

export function groupBy(rs, k) {
	const g = new Map();
	for (const r of rs) {
		const v = r[k];
		if (v == null || v === "") continue;
		if (!g.has(v)) g.set(v, []);
		g.get(v).push(r);
	}
	return g;
}

export function distinctCount(rs, k) {
	const s = new Set();
	for (const r of rs) if (r[k] != null && r[k] !== "") s.add(r[k]);
	return s.size;
}

// Which facet to list: a chosen one (by) if it still has more than one
// value, else the first level of the perspective with more than one value,
// else any facet that still has more than one.
export function pickLevel(counts, levels, by) {
	if (by && counts[by] > 1) return by;
	return levels.find((k) => counts[k] > 1) || FACET_KEYS.find((k) => counts[k] > 1) || "";
}

export function sortValues(k, values) {
	const order = ORDER[k];
	return order
		? [...values].sort((a, b) => order.indexOf(a) - order.indexOf(b))
		: [...values].sort((a, b) => String(a).localeCompare(String(b)));
}

export function utilPct(actual, budget) {
	return budget > 0 ? Math.round((actual / budget) * 100) : null;
}

export function fmtAmount(n, full = false) {
	const v = Number(n) || 0;
	if (full) return "₹" + new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(v);
	const cr = v / 1e7;
	const abs = Math.abs(cr);
	if (abs >= 100)
		return `₹${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(cr)} Cr`;
	if (abs >= 0.1 || v === 0) return `₹${cr.toFixed(2)} Cr`;
	return `₹${(v / 1e5).toFixed(1)} L`;
}

export const signedAmount = (v, full = false) =>
	v ? `${v > 0 ? "+" : "−"}${fmtAmount(Math.abs(v), full)}` : "–";

// --- period ----------------------------------------------------------------
// YTD (the default) runs from April to the latest month with actuals and
// moves on by itself as months are synced; a link keeps "YTD", not a month.
// A single month or a From-To range is fixed. Months are 0 = April.
export function resolvePeriod(s, lastPeriod) {
	const last = Math.max(0, (lastPeriod || 12) - 1);
	const clamp = (v, d) => (v == null ? d : Math.min(Math.max(v, 0), last));
	if (s.pm === "month") {
		const m = clamp(s.pt, last);
		return { mode: "month", from: m, thru: m, last, label: MONTHS[m] };
	}
	if (s.pm === "range") {
		const thru = clamp(s.pt, last);
		const from = Math.min(clamp(s.pf, 0), thru);
		const label = from === thru ? MONTHS[thru] : `${MONTHS[from]}–${MONTHS[thru]}`;
		return { mode: "range", from, thru, last, label };
	}
	// YTD runs from April to a chosen month; by default the latest with actuals.
	const thru = clamp(s.pt, last);
	return { mode: "ytd", from: 0, thru, last, label: `YTD · Apr–${MONTHS[thru]}` };
}

// --- URL state ------------------------------------------------------------
// The page keeps its state in the route query so Back, reload and shared
// links reproduce the screen: ex=org&f_unit=A&by=cc&sort=n&pm=range&pf=3&pt=5

const asList = (v) => (v == null ? [] : Array.isArray(v) ? v : [v]);

export function stateFromQuery(q) {
	const sel = Object.fromEntries(
		FACET_KEYS.map((k) => [k, new Set(asList(q[`f_${k}`]).map(String))])
	);
	const month = (v) => {
		const n = v != null && v !== "" ? Number(v) : null;
		return Number.isInteger(n) && n >= 0 && n <= 11 ? n : null;
	};
	return {
		persp: PERSPECTIVES[q.ex] ? q.ex : "org",
		by: FACETS[q.by] ? q.by : "",
		sort: q.sort === "n" ? "n" : "",
		pm: ["month", "range"].includes(q.pm) ? q.pm : "",
		pf: month(q.pf),
		pt: month(q.pt),
		sel,
	};
}

export function queryFromState(s, base = {}) {
	const q = {};
	for (const [k, v] of Object.entries(base)) {
		if (!["ex", "by", "sort", "pm", "pf", "pt", "thru"].includes(k) && !k.startsWith("f_"))
			q[k] = v;
	}
	if (s.persp !== "org") q.ex = s.persp;
	for (const k of FACET_KEYS) if (s.sel[k].size) q[`f_${k}`] = [...s.sel[k]];
	if (s.by) q.by = s.by;
	if (s.sort) q.sort = s.sort;
	if (s.pm) q.pm = s.pm;
	if (s.pm === "range" && s.pf != null) q.pf = String(s.pf);
	// YTD keeps its through month too (none = the latest with actuals).
	if (s.pt != null) q.pt = String(s.pt);
	return q;
}
