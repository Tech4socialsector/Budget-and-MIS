// Small friendly toasts shown once a user-initiated report load finishes (right
// after its skeleton loader goes away). Kept in one place so every report page
// words them the same way. Inline error banners stay as they are - these are
// an extra, non-blocking signal.
import { toast } from "frappe-ui";

function errorText(e) {
	return e?.messages?.[0] || e?.message || (typeof e === "string" ? e : "");
}

// `count` = number of rows/cards loaded; 0 shows a gentle "nothing found" note.
export function toastReportLoaded(label, count) {
	if (count === 0) {
		toast.info(`No data found for ${label}. Try different filters.`);
		return;
	}
	const detail =
		typeof count === "number" ? ` · ${count} ${count === 1 ? "item" : "items"} loaded` : "";
	toast.success(`${label} is ready${detail}`);
}

export function toastReportError(label, e) {
	const reason = errorText(e);
	toast.error(`Couldn't load ${label}${reason ? `: ${reason}` : ". Please try again."}`);
}
