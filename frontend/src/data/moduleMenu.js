// The app's modules, grouped the way people use them, for the Modules menu
// (TopNavbar on computers, MobileNav on phones). This used to be the tiles
// on the Home page; Home is now the Explore view, so the same list moved
// here unchanged: same groups, order, labels, icons and destinations.
import { computed } from "vue";
import { useRouter } from "vue-router";
import { modulesResource, isSidebarModule } from "@/data/modules";

// Groups keyed by App Module Setting name; within a group, modules keep
// their own Sort Order. A module not listed in any group is not shown - add
// a new module's name to the right group here.
export const MODULE_GROUPS = [
	{
		key: "reports",
		label: "Reports",
		modules: [
			"budget_dashboard",
			"budget_summary",
			"budget_vs_actual",
			"mis_reports",
			"foundation_consolidated",
		],
	},
	{
		key: "budget",
		label: "Budget Planning",
		modules: ["budget_import_template", "budget_import_upload"],
	},
	{
		key: "admin",
		label: "Administration",
		modules: ["erp_actuals", "combination_reconciliation", "data_import", "budget_master"],
	},
	{ key: "help", label: "Help", modules: ["user_guide", "help_support"] },
];

// One short line under each module's name.
export const MODULE_BLURBS = {
	budget_dashboard: "Planned against actual spend",
	budget_summary: "Full budget, head to item",
	budget_vs_actual: "Planned against actual spend",
	foundation_consolidated: "Six consolidated views",
	mis_reports: "Month-wise, year over year",
	budget_import_template: "Download your template",
	budget_import_upload: "Upload your filled budget",
	erp_actuals: "Raw actuals from the ERP",
	data_import: "Bulk-import records",
	combination_reconciliation: "Find unmapped spending",
	budget_master: "Units, cost centers and more",
	user_guide: "How every page works",
	help_support: "Raise a support ticket",
};

export function useModuleMenu() {
	const router = useRouter();

	// A "SPA Page" item opens one of this app's pages by its named route; a
	// "DocType" item opens the generic DoctypeList route by its slug. The
	// router's own beforeEach resolves the right module (or none) for
	// wherever this lands, as for a direct URL visit.
	function openItem(item) {
		if (!item) return;
		if (item.page_route) router.push({ name: item.page_route });
		else router.push({ name: "DoctypeList", params: { doctypeRoute: item.route } });
	}

	// A direct-mode module's own destination, in one of three shapes.
	// tileLabel is passed so a page opened for a role under another name
	// (DASHBOARD_REDIRECT_BY_ROLE in api/modules.py: a Finance Unit
	// Coordinator's "Dashboard" opens Budget vs Actual) can show that name.
	function openDirect(direct, tileLabel) {
		if (direct.type === "Page") {
			router.push({ name: direct.page_route, query: tileLabel ? { tileLabel } : undefined });
		} else if (direct.type === "DocType") {
			router.push({ name: "DoctypeList", params: { doctypeRoute: direct.route } });
		} else if (direct.type === "URL") {
			window.open(direct.url, "_blank", "noopener");
		}
	}

	const items = computed(() => {
		const out = [];
		for (const mod of modulesResource.data || []) {
			if (isSidebarModule(mod)) {
				out.push({
					key: "mod-" + mod.label,
					name: mod.name,
					label: mod.label,
					icon: mod.icon,
					onClick: () => openItem(mod.doctypes?.[0]),
				});
				continue;
			}
			if (!mod.direct) continue;
			// The Dashboard is the Home page now. It stays listed only where a
			// role's Dashboard opens another page.
			if (mod.direct.type === "Page" && mod.direct.page_route === "BudgetDashboard")
				continue;
			out.push({
				key: "direct-" + mod.name,
				name: mod.name,
				label: mod.label,
				icon: mod.icon,
				external: mod.direct.type === "URL",
				onClick: () => openDirect(mod.direct, mod.label),
			});
		}
		return out;
	});

	const groups = computed(() =>
		MODULE_GROUPS.map((g) => ({
			...g,
			items: items.value.filter((i) => g.modules.includes(i.name)),
		})).filter((g) => g.items.length)
	);

	return { groups, loading: computed(() => modulesResource.loading && !modulesResource.data) };
}
