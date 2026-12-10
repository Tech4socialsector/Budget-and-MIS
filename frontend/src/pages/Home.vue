<template>
	<AppLayout>
		<div ref="fitRoot" class="flex flex-col gap-3">
			<!-- A soft tinted panel (not a dashed placeholder-style border) and a
      time-of-day greeting - small touches that make this read as a real
      landing page rather than an empty-state box waiting for content. -->
			<div
				class="home-hero flex flex-col gap-3 border-b border-gray-200 pb-3 dark:border-gray-800 md:flex-row md:items-end md:justify-between md:gap-8"
			>
				<div class="min-w-0">
					<h2
						class="home-hero-title home-rise flex flex-wrap items-center gap-x-2.5 text-gray-900 dark:text-gray-100"
					>
						<LucideIcon
							:name="timeOfDay.icon"
							class="home-hero-icon h-5 w-5 flex-shrink-0"
							:class="timeOfDay.tint"
						/>
						<span
							>{{ greeting }},
							<span class="home-hero-name">{{ firstName }}</span></span
						>
					</h2>
					<p
						class="home-hero-text home-rise mt-1 text-gray-600 dark:text-gray-300"
						style="animation-delay: 80ms"
					>
						Here is how FY {{ fyLabel }} is shaping up. Open a module to dig in.
					</p>
				</div>

				<!-- The financial year (April to March) as one timeline: four quarter
        segments that fill with the days elapsed and a dot on today, with the
        date next to the months left - compact, three short lines. -->
				<div
					class="home-rise w-full flex-shrink-0 md:w-[26rem]"
					style="animation-delay: 140ms"
					role="img"
					:title="todayFull"
					:aria-label="`${todayFull}. FY ${fyLabel}, quarter ${
						fyQuarter + 1
					}, ${fyMonthsLeft} ${fyMonthsLeft === 1 ? 'month' : 'months'} left`"
				>
					<div
						class="flex items-center justify-between gap-2 text-xs leading-4 text-gray-600 dark:text-gray-300"
					>
						<span
							class="rounded-full border border-orange-200 bg-orange-50 px-2 font-semibold tracking-wide text-orange-700 dark:border-orange-900/60 dark:bg-orange-900/30 dark:text-orange-300"
							>FY {{ fyLabel }}</span
						>
						<span class="whitespace-nowrap">
							<b class="text-orange-600 dark:text-orange-400">{{ todayShort }}</b>
							<span class="mx-1 text-gray-300 dark:text-gray-600">&middot;</span>
							<b class="text-gray-900 dark:text-gray-100">{{ fyMonthsLeft }}</b>
							{{ fyMonthsLeft === 1 ? "month" : "months" }} left
						</span>
					</div>

					<div
						class="home-timeline"
						:style="{ '--i': fyQuarter, '--f': fyQuarters[fyQuarter].fill / 100 }"
					>
						<!-- Today: a dot on the bar. -->
						<span class="home-today-dot bg-orange-500" aria-hidden="true" />
						<div class="flex gap-1">
							<div
								v-for="q in fyQuarters"
								:key="q.label"
								class="h-2 flex-1 overflow-hidden rounded-full bg-gray-200 dark:bg-gray-800"
							>
								<div
									v-if="q.fill > 0"
									class="home-seg h-full rounded-full"
									:class="
										q.current
											? 'bg-gradient-to-r from-orange-400 to-orange-500'
											: 'bg-orange-300 dark:bg-orange-500/60'
									"
									:style="{ width: q.fill + '%', '--d': q.index * 160 + 'ms' }"
								/>
							</div>
						</div>
					</div>

					<div class="mt-1 grid grid-cols-4 gap-1 text-xs leading-none">
						<p
							v-for="q in fyQuarters"
							:key="q.label"
							class="whitespace-nowrap text-gray-500 dark:text-gray-400"
						>
							<span
								class="font-semibold"
								:class="
									q.current
										? 'text-orange-600 dark:text-orange-400'
										: 'text-gray-700 dark:text-gray-200'
								"
								>{{ q.label }}</span
							>
							{{ q.range }}
						</p>
					</div>
				</div>
			</div>

			<!-- Two columns: the module tiles (same size as always) on the left half,
      the budget & actuals overview (scoped to the user's own units) on the
      right half. Sized so the whole page fits a laptop/desktop screen
      without scrolling. On a phone the overview comes first, then the modules. -->
			<div class="grid items-start gap-6 lg:grid-cols-2 xl:gap-8">
				<nav aria-label="Modules" class="order-2 lg:order-1">
					<!-- Loading skeleton while the role-filtered modules load. -->
					<ModuleTilesSkeleton v-if="modulesResource.loading && !modulesResource.data" />
					<!-- Modules as wide list cards under section headings: the 4.5rem
          icon on the left, name and a one-line description on the right.
          Two per row, three on wide screens (so the page still fits
          without scrolling). A section with no modules is left out. -->
					<div v-else class="flex flex-col gap-3">
						<section v-for="(group, groupIndex) in homeCards" :key="group.key">
							<div class="mb-1.5 flex items-center gap-3">
								<h2
									class="home-section-title flex-shrink-0 text-gray-600 dark:text-gray-300"
								>
									{{ group.label }}
								</h2>
								<span
									v-if="groupIndex > 0"
									class="h-px flex-1 bg-gray-200 dark:bg-gray-800"
								/>
							</div>
							<div
								class="grid grid-cols-1 gap-2 sm:grid-cols-2 min-[1600px]:grid-cols-3"
							>
								<button
									v-for="tile in group.tiles"
									:key="tile.key"
									type="button"
									class="group flex items-center gap-3.5 rounded-2xl border border-gray-200 bg-white p-2 pr-3 text-left shadow-sm transition-all duration-150 ease-out hover:-translate-y-0.5 hover:border-gray-300 hover:shadow-md active:translate-y-0 active:scale-[0.99] dark:border-gray-800 dark:bg-gray-900 dark:hover:border-gray-700"
									@click="tile.onClick"
								>
									<span
										class="flex h-16 w-16 flex-shrink-0 items-center justify-center rounded-xl bg-gray-50 ring-1 ring-gray-200 transition-colors duration-150 group-hover:bg-white dark:bg-gray-800 dark:group-hover:bg-gray-700 dark:ring-gray-700 sm:h-[4.5rem] sm:w-[4.5rem]"
									>
										<LucideIcon
											:name="tile.icon || 'layout-grid'"
											class="h-7 w-7 text-gray-600 transition-colors duration-150 group-hover:text-gray-900 dark:text-gray-300 dark:group-hover:text-gray-100 sm:h-8 sm:w-8"
										/>
									</span>
									<span class="min-w-0 flex-1">
										<span
											class="home-tile-name block text-gray-900 dark:text-gray-100"
											>{{ tile.label }}</span
										>
										<span
											v-if="MODULE_BLURBS[tile.name]"
											class="home-tile-blurb mt-0.5 line-clamp-2 block leading-snug text-gray-600 dark:text-gray-300"
											>{{ MODULE_BLURBS[tile.name] }}</span
										>
									</span>
									<LucideIcon
										name="chevron-right"
										class="h-4 w-4 flex-shrink-0 text-gray-300 transition-all duration-150 group-hover:translate-x-0.5 group-hover:text-gray-500 dark:text-gray-600"
									/>
								</button>
							</div>
						</section>
					</div>
				</nav>

				<div class="order-1 min-w-0 lg:order-2">
					<HomeOverview />
				</div>
			</div>

			<ErrorMessage v-if="modulesResource.error" :message="modulesResource.error" />
		</div>
	</AppLayout>
</template>

<script setup>
import { computed, onMounted } from "vue";
import { useRouter } from "vue-router";
import { ErrorMessage } from "frappe-ui";
import AppLayout from "@/layouts/AppLayout.vue";
import LucideIcon from "@/components/LucideIcon.vue";
import ModuleTilesSkeleton from "@/components/ModuleTilesSkeleton.vue";
import HomeOverview from "@/components/HomeOverview.vue";
import { session } from "@/data/session";
import { setPageTitle } from "@/data/pageTitle";
import { modulesResource, isSidebarModule } from "@/data/modules";
import { useFitToViewport } from "@/composables/useFitToViewport";

// Home is an at-a-glance page: shrink it to the screen instead of scrolling.
const { el: fitRoot } = useFitToViewport();

onMounted(() => {
	setPageTitle("Home");
	// The router guard's own ensureModulesLoaded() already fetches this on
	// first navigation into the app (including straight to /home) - calling
	// fetch() again here unconditionally could abort that still-in-flight
	// request (frappe-ui cancels a superseded call via AbortController), and
	// the resulting "signal is aborted without reason" rejection had no
	// .catch() to swallow it, so it landed in modulesResource.error and
	// rendered as a raw, user-visible error below the tiles. Skip the
	// redundant fetch whenever one is already loading or has already
	// resolved, and always catch (matching every other modulesResource.fetch()
	// call site in the app) so even a genuine abort never surfaces here.
	if (!modulesResource.data && !modulesResource.loading) {
		modulesResource.fetch().catch(() => {});
	}
});

const router = useRouter();

// First name only, not the full "Full Name" string - a greeting reads
// warmer addressing "Jerald" than "Jerald Smith", and session.user (an
// email/username) is the fallback only when full_name isn't set at all.
const firstName = computed(() => (session.full_name || session.user || "").split(" ")[0]);

const now = new Date();

const todayShort = now.toLocaleDateString("en-IN", {
	weekday: "short",
	day: "numeric",
	month: "short",
});
const todayFull = now.toLocaleDateString("en-IN", {
	weekday: "long",
	day: "numeric",
	month: "long",
	year: "numeric",
});

const timeOfDay = computed(() => {
	const hour = now.getHours();
	if (hour < 12) return { greeting: "Good morning", icon: "sun", tint: "text-amber-500" };
	if (hour < 17) return { greeting: "Good afternoon", icon: "sun", tint: "text-orange-500" };
	return { greeting: "Good evening", icon: "moon", tint: "text-blue-500 dark:text-blue-300" };
});
const greeting = computed(() => timeOfDay.value.greeting);

// Indian financial year: 1 April to 31 March.
const fyStartYear = now.getMonth() >= 3 ? now.getFullYear() : now.getFullYear() - 1;
const fyLabel = `${fyStartYear}-${String((fyStartYear + 1) % 100).padStart(2, "0")}`;
const fyCurrent = (now.getMonth() - 3 + 12) % 12;
const fyQuarter = Math.floor(fyCurrent / 3);
const QUARTER_RANGES = ["Apr–Jun", "Jul–Sep", "Oct–Dec", "Jan–Mar"];
// Each quarter fills by days elapsed, so it moves a little every day.
const fyQuarters = QUARTER_RANGES.map((range, index) => {
	const start = new Date(fyStartYear, 3 + index * 3, 1);
	const end = new Date(fyStartYear, 6 + index * 3, 1);
	const fill = Math.round(Math.min(1, Math.max(0, (now - start) / (end - start))) * 100);
	return { index, label: `Q${index + 1}`, range, fill, current: index === fyQuarter };
});
const fyMonthsLeft = 11 - ((now.getMonth() - 3 + 12) % 12);

// Only a sidebar module (18-item Settings & Master Data: doctypes you
// manage, not reports you read) keeps the "one tile opens a sidebar full
// of items" shape - a sidebar makes sense for a settings area you move
// between record types within. Every other module is direct mode: its own
// single tile (Budget Summary, Budget vs Actual, Help & Support, ...)
// navigates straight to its Page/DocType or opens its URL, matching how a
// single report or external link is used: open it, read it, leave - not a
// list you browse within.
const homeTiles = computed(() => {
	const modules = modulesResource.data || [];
	const tiles = [];

	for (const mod of modules) {
		if (isSidebarModule(mod)) {
			tiles.push({
				key: "mod-" + mod.label,
				name: mod.name,
				label: mod.label,
				icon: mod.icon,
				onClick: () => openItem(mod.doctypes?.[0]),
			});
			continue;
		}

		if (!mod.direct) continue;
		tiles.push({
			key: "direct-" + mod.name,
			name: mod.name,
			label: mod.label,
			icon: mod.icon,
			onClick: () => openDirect(mod.direct, mod.label),
		});
	}

	return tiles;
});

// Home sections: the tiles grouped the way people use them, keyed by App
// Module Setting name; within a section, tiles keep their own Sort Order.
// A module not listed in any group is not shown on Home - add a new
// module's name to the right group here.
const HOME_GROUPS = [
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

// One short line under each module's name on its Home card.
const MODULE_BLURBS = {
	budget_dashboard: "Foundation-wide overview",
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

const homeCards = computed(() => {
	const tiles = homeTiles.value;
	const cards = HOME_GROUPS.map((group) => {
		const groupTiles = tiles.filter((tile) => group.modules.includes(tile.name));
		return { ...group, tiles: groupTiles };
	});
	return cards.filter((card) => card.tiles.length);
});

// A "SPA Page" item opens one of this app's built-in pages by its named
// route directly; a "DocType" item opens the generic DoctypeList route
// instead, keyed by its route slug param - mirrors AppSidebar.vue's own
// page_route/doctype_name branch for the same item shape. Deliberately does
// NOT call setActiveModule/clearActiveModule itself - router.js's own
// beforeEach already resolves the right module (or none, via
// isSidebarModule) for whichever route this lands on, the same way a
// direct URL visit or page refresh does, so this stays a single source of
// truth instead of two call sites that could disagree.
function openItem(item) {
	if (!item) return;
	if (item.page_route) {
		router.push({ name: item.page_route });
	} else {
		router.push({ name: "DoctypeList", params: { doctypeRoute: item.route } });
	}
}

// A direct-mode module's own destination (mod.direct) - one tile, one of
// three shapes depending on direct_item_type set in App Module Setting.
// tileLabel is the clicked tile's own label ("Dashboard") - passed through
// as a query param so the destination page can show that instead of its
// own default title when a role's tile has been redirected to a different
// page under the hood (DASHBOARD_REDIRECT_BY_ROLE in api/modules.py - e.g.
// Finance Unit Coordinator's "Dashboard" tile actually opens Budget vs
// Actual). A direct visit to that page's own URL/tile never carries this
// param, so it still shows its own real title in every other case.
function openDirect(direct, tileLabel) {
	if (direct.type === "Page") {
		router.push({ name: direct.page_route, query: tileLabel ? { tileLabel } : undefined });
	} else if (direct.type === "DocType") {
		router.push({ name: "DoctypeList", params: { doctypeRoute: direct.route } });
	} else if (direct.type === "URL") {
		window.open(direct.url, "_blank", "noopener");
	}
}
</script>

<style scoped>
/* Small uppercase section label. A dedicated class because frappe-ui's
text-size utilities carry their own font weight. */
.home-section-title {
	font-size: 0.75rem;
	font-weight: 600;
	letter-spacing: 0.06em;
	text-transform: uppercase;
}
.home-hero-title {
	font-size: 1rem;
	font-weight: 700;
	line-height: 1.5rem;
	letter-spacing: -0.015em;
}
.home-hero-name {
	position: relative;
	white-space: nowrap;
}
/* Orange underline stroke under the name, the Foundation's accent colour. */
.home-hero-name::after {
	content: "";
	position: absolute;
	left: 0;
	right: 0;
	bottom: -2px;
	height: 2px;
	border-radius: 2px;
	background: #e8792a;
	transform-origin: left;
}
/* Timeline: just the bar; today's dot is positioned over it. */
.home-timeline {
	position: relative;
	margin-top: 0.375rem;
}
/* Four equal segments with 0.25rem gaps, so the dot sits at:
left = (segments before it) * (width + gap) + fraction of the quarter
elapsed * width. --i and --f come from the template. */
.home-today-dot {
	position: absolute;
	top: 50%;
	left: calc(var(--i) * ((100% - 0.75rem) / 4 + 0.25rem) + var(--f) * (100% - 0.75rem) / 4);
	width: 0.75rem;
	height: 0.75rem;
	border-radius: 9999px;
	border: 2px solid var(--surface-white, #fff);
	transform: translate(-50%, -50%);
}
/* Ripple ring radiating from today's dot. */
.home-today-dot::after {
	content: "";
	position: absolute;
	inset: -2px;
	border-radius: 9999px;
	border: 2px solid #e8792a;
	opacity: 0;
}
.home-tile-blurb {
	font-size: 0.8125rem;
}
.home-hero-text {
	font-size: 0.8125rem;
	line-height: 1.25rem;
}
@media (prefers-reduced-motion: no-preference) {
	.home-rise {
		animation: home-rise 500ms cubic-bezier(0.2, 0, 0, 1) both;
		animation-delay: 40ms;
	}
	.home-hero-name::after {
		animation: home-underline 600ms 450ms cubic-bezier(0.2, 0, 0, 1) both;
	}
	/* Quarters fill left to right one after another, then today's dot
  pops in. */
	.home-seg {
		transform-origin: left;
		animation: home-seg-grow 700ms var(--d, 0ms) cubic-bezier(0.2, 0, 0, 1) both;
	}
	.home-today-dot {
		animation: home-today-in 450ms 900ms cubic-bezier(0.2, 0, 0, 1) both;
	}
	.home-today-dot::after {
		animation: home-ripple 2.4s 1.8s ease-out infinite;
	}
	.home-hero-icon {
		animation: home-icon 6s ease-in-out infinite;
	}
}
@keyframes home-rise {
	from {
		opacity: 0;
		transform: translateY(8px);
	}
	to {
		opacity: 1;
		transform: none;
	}
}
@keyframes home-underline {
	from {
		transform: scaleX(0);
	}
	to {
		transform: scaleX(1);
	}
}
@keyframes home-seg-grow {
	from {
		transform: scaleX(0);
	}
	to {
		transform: scaleX(1);
	}
}
@keyframes home-today-in {
	from {
		opacity: 0;
		transform: translate(-50%, -50%) scale(0.4);
	}
	to {
		opacity: 1;
		transform: translate(-50%, -50%);
	}
}
@keyframes home-ripple {
	0% {
		opacity: 0.7;
		transform: scale(1);
	}
	100% {
		opacity: 0;
		transform: scale(2.6);
	}
}
@keyframes home-icon {
	0%,
	100% {
		transform: translateY(0) rotate(0deg);
	}
	50% {
		transform: translateY(-2px) rotate(12deg);
	}
}
.home-tile-name {
	font-size: 0.8125rem;
	font-weight: 600;
	line-height: 1.25rem;
}
</style>
