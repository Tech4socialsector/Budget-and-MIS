import { ref } from "vue";

// Frappe Flow's launcher (frappe/flow/launcher.py) adds its script to
// /budget-mis pages only for users who may use Flow (System Manager or the
// "Flow User" role) once Flow is set up, and the script defines
// window.flow. So window.flow existing is the permission check: no Flow
// button shows for anyone else. The script is deferred, so check again
// once the page has loaded.
export const flowAvailable = ref(false);

function detect() {
	flowAvailable.value = typeof window !== "undefined" && !!window.flow;
}
detect();
if (typeof window !== "undefined") {
	window.addEventListener("load", detect);
	setTimeout(detect, 1500);
}

// Flow's own panel, used as Flow ships it: nothing here creates, titles or remembers
// chats, or changes how the panel behaves. Flow decides everything.
export function openFlow() {
	if (!window.flow) return;
	window.flow.toggle();
}
