<template>
  <template v-for="(p, i) in parts" :key="i">
    <a v-if="p.href" :href="p.href" target="_blank" rel="noopener noreferrer" :class="{ b: p.b }">{{ p.t }}</a>
    <strong v-else-if="p.b">{{ p.t }}</strong>
    <template v-else>{{ p.t }}</template>
  </template>
</template>

<script setup>
// Texte riche de la fresque : une liste de morceaux {t, b (gras), href (lien)}. Jamais de HTML brut.
defineProps({ parts: { type: Array, default: () => [] } })
</script>
