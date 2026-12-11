<template>
	<!-- Highest value / A–Z: the same two-way sort switch everywhere. -->
	<div class="t-seg sm" role="group" aria-label="Sort">
		<button :class="{ on: !modelValue }" @click="$emit('update:modelValue', '')">
			{{ first }}
		</button>
		<button :class="{ on: modelValue === 'n' }" @click="$emit('update:modelValue', 'n')">
			{{ second }}
		</button>
	</div>
</template>

<script setup>
defineProps({
	modelValue: { type: String, default: "" },
	first: { type: String, default: "Highest value" },
	second: { type: String, default: "A–Z" },
});
defineEmits(["update:modelValue"]);
</script>
