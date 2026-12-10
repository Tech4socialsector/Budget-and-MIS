// Shared total/format helpers for the phase-sheet report shape returned by
// budget_mis.api.budget_summary.get_budget_summary - each head/sub-head/
// item row carries q1..q4, each a [month1, month2, month3] amount array.
// Used by BudgetSummaryCards.vue, BudgetSummaryTable.vue and BudgetDashboard.vue
// so the three views can never drift on how a total is computed.
export const QUARTERS = ["q1", "q2", "q3", "q4"];

// Fixed-order categorical palette (validated for CVD-safe adjacent
// separation). Never cycled past its own length in practice - this app
// only ever has a handful of expense heads.
export const CATEGORICAL = [
	"#2a78d6",
	"#eb6834",
	"#1baf7a",
	"#eda100",
	"#e87ba4",
	"#008300",
	"#4a3aa7",
	"#e34948",
];
export const CATEGORICAL_DARK = [
	"#3987e5",
	"#d95926",
	"#199e70",
	"#c98500",
	"#d55181",
	"#008300",
	"#9085e9",
	"#e66767",
];

// Matches BudgetSummaryTable.vue's fixed blue/orange banner colors exactly,
// so every chart on the page reads as one consistent color language.
export const PIE_COLORS = { direct: "#1e5fa8", grants: "#e8792a" };

export function isDarkMode() {
	return typeof document !== "undefined" && document.documentElement.classList.contains("dark");
}

export function accentColor(i, muted = false) {
	const palette = isDarkMode() ? CATEGORICAL_DARK : CATEGORICAL;
	const hex = palette[i % palette.length];
	return muted ? hex + "99" : hex;
}

// Head names are admin-configured template text (see budget_summary.py's
// TOP_LEVEL_HEADS), not a fixed enum - this only recognizes the handful of
// names actually seen in practice and falls back to a generic icon for
// anything else, rather than failing on a head the template introduces later.
const HEAD_ICONS = {
	"CAPITAL EXPENSES": "briefcase",
	"OPERATING EXPENSES": "settings",
	"COVID SUPPORT": "shield",
};

// Keyword fallback (checked in order) so sub heads and any head the template
// introduces later still get a meaningful icon instead of a generic folder.
const ICON_KEYWORDS = [
	[/capital/, "briefcase"],
	[/covid/, "shield"],
	[/medical|health/, "heart"],
	[/people|salar|staff|human|hr\b|personnel|employee/, "users"],
	[/student|scholar/, "award"],
	[/travel|transport|vehicle/, "map-pin"],
	[/program|project/, "clipboard"],
	[/grant|donat/, "gift"],
	[/infra|building|construct|civil|campus|rent|facilit/, "home"],
	[/equipment|asset|furniture|machin/, "tool"],
	[/software|technology|computer|\bit\b|digital/, "monitor"],
	[/training|learning|library|book/, "book-open"],
	[/other/, "layers"],
	[/operating/, "settings"],
];

export function headIcon(name) {
	const key = (name || "").trim().toUpperCase();
	if (HEAD_ICONS[key]) return HEAD_ICONS[key];
	const lower = key.toLowerCase();
	const hit = ICON_KEYWORDS.find(([re]) => re.test(lower));
	return hit ? hit[1] : "folder";
}

export function quarterSum(arr) {
	return (arr || []).reduce((a, b) => a + (Number(b) || 0), 0);
}

// Real report rows always carry their own q1..q4 amounts. Synthetic
// aggregate nodes built for the drill-down UI (e.g. a "Grand Total" or
// "Direct Work" node assembled from several heads) instead carry empty
// q1..q4 placeholders and rely entirely on their sub_heads/items - so a
// node with no quarter amounts of its own but with children falls back to
// summing them, instead of silently reporting zero.
export function rowTotal(row) {
	const own = QUARTERS.reduce((sum, q) => sum + quarterSum(row?.[q]), 0);
	if (own) return own;
	const children = row?.sub_heads?.length ? row.sub_heads : row?.items;
	if (children?.length) return children.reduce((sum, child) => sum + rowTotal(child), 0);
	return 0;
}

export function nonZeroSubHeads(head) {
	return (head.sub_heads || []).filter((s) => rowTotal(s) > 0);
}

// Business rule from the original page: any item literally named
// "Grants & Donations", at head-item or sub-head-item level, is summed
// separately; everything else counts as "Direct Work".
export function grantsAmount(heads) {
	let total = 0;
	for (const head of heads) {
		for (const item of head.items || []) {
			if (item.name === "Grants & Donations") total += rowTotal(item);
		}
		for (const sub of head.sub_heads || []) {
			for (const item of sub.items || []) {
				if (item.name === "Grants & Donations") total += rowTotal(item);
			}
		}
	}
	return total;
}

export function formatINR(n) {
	return "₹" + new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(n || 0);
}

export function formatCr(n) {
	return (
		"₹" +
		new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format((n || 0) / 1e7) +
		" Cr"
	);
}
