<template>
	<AppLayout>
		<!-- Home is the Explore view: budget and actuals across four
		perspectives, with drill-down popups down to each record. The modules
		that used to be tiles here are in the top bar's Modules menu. -->
		<ExploreTab />
	</AppLayout>
</template>

<script setup>
import { onMounted } from "vue";
import AppLayout from "@/layouts/AppLayout.vue";
import ExploreTab from "@/components/explorer/ExploreTab.vue";
import { setPageTitle } from "@/data/pageTitle";

onMounted(() => setPageTitle("Home"));
</script>
