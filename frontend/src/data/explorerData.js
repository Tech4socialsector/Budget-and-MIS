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
	cc: { label: "Cost Center" },
	state: { label: "State" },
	loc: { label: "Location" },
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
		levels: ["ou", "unit", "cc", "loc"],
		hint: "Operating Unit → Unit → Cost Center → Location",
	},
	geo: {
		label: "Geography",
		levels: ["state", "loc", "unit", "cc"],
		hint: "State → Location → Unit → Cost Center",
	},
	exp: {
		label: "Programme expense",
		levels: ["head", "sub", "type", "unit"],
		hint: "Head → Sub Head → Type of Expense → Unit",
	},
	time: {
		label: "Time",
		levels: ["q", "month", "sub", "type"],
		hint: "Quarter → Month → Sub Head → Type of Expense",
	},
};

// Facets that the search box and the summary breakups cover. Months and
// quarters are reached through the Time perspective instead.
export const SEARCH_KEYS = ["ou", "unit", "cc", "loc", "state", "head", "sub", "type"];
export const BREAKUP_KEYS = ["unit", "state", "sub", "type", "cc", "loc"];

const tidy = (s) =>
	String(s ?? "")
		.replace(/\s+/g, " ")
		.trim();

export function decode(payload) {
	const p = payload || {};
	const entries = (p.entries || []).map(([ou, unit, cc, loc, state]) => ({
		ou: tidy(ou),
		unit: tidy(unit),
		cc: tidy(cc),
		loc: tidy(loc),
		state: tidy(state),
	}));
	const items = (p.items || []).map(([head, sub, type, seq]) => ({
		head: tidy(head),
		sub: tidy(sub),
		type: tidy(type),
		seq,
	}));
	const records = [];
	for (const [e, i, y, m, b, a] of p.rows || []) {
		const en = entries[e];
		const it = items[i];
		if (!en || !it) continue;
		records.push({
			...en,
			...it,
			entry: e,
			y,
			m,
			q: QUARTERS[Math.floor(m / 3)],
			month: MONTHS[m],
			b,
			a,
		});
	}
	const adjustments =
		p.adjustments == null
			? null
			: p.adjustments
					.map(([e, i, m, amount, method]) => {
						const en = entries[e];
						if (!en) return null;
						const it = items[i] || { head: null, sub: null, type: null, seq: null };
						return {
							...en,
							...it,
							entry: e,
							y: (p.years || []).length - 1,
							m,
							q: QUARTERS[Math.floor(m / 3)],
							month: MONTHS[m],
							amount,
							method,
						};
					})
					.filter(Boolean);
	return {
		years: p.years || [],
		lastPeriods: p.lastPeriods || p.last_periods || [],
		records,
		adjustments,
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

// Year-to-date pace against the year-to-date budget, in gentle colours:
// under 85% slow, 85-105% on track, over 105% over.
export function paceTone(pct) {
	if (pct == null) return "none";
	if (pct > 105) return "over";
	if (pct >= 85) return "ok";
	return "slow";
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

// --- URL state ------------------------------------------------------------
// The tab keeps its state in the route query so Back, reload and shared
// links reproduce the screen: ex=org&f_unit=A&f_unit=B&by=cc&sort=a&thru=7

const asList = (v) => (v == null ? [] : Array.isArray(v) ? v : [v]);

export function stateFromQuery(q) {
	const sel = Object.fromEntries(
		FACET_KEYS.map((k) => [k, new Set(asList(q[`f_${k}`]).map(String))])
	);
	const thru = q.thru != null && q.thru !== "" ? Number(q.thru) : null;
	return {
		persp: PERSPECTIVES[q.ex] ? q.ex : "org",
		by: FACETS[q.by] ? q.by : "",
		sort: ["a", "u", "n"].includes(q.sort) ? q.sort : "",
		thru: Number.isInteger(thru) && thru >= 0 && thru <= 11 ? thru : null,
		sel,
	};
}

export function queryFromState(s, base = {}) {
	const q = {};
	for (const [k, v] of Object.entries(base)) {
		if (!(k === "ex" || k === "by" || k === "sort" || k === "thru" || k.startsWith("f_")))
			q[k] = v;
	}
	if (s.persp !== "org") q.ex = s.persp;
	for (const k of FACET_KEYS) if (s.sel[k].size) q[`f_${k}`] = [...s.sel[k]];
	if (s.by) q.by = s.by;
	if (s.sort) q.sort = s.sort;
	if (s.thru != null) q.thru = String(s.thru);
	return q;
}
