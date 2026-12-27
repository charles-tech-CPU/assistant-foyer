<template>
  <section class="ac-map" aria-label="Carte du jeu">
    <!-- Carte : l'image du jeu et ses zones cliquables (polygones en pixels de l'image) -->
    <svg
      v-if="map.image && map.width && map.height"
      :viewBox="`0 0 ${map.width} ${map.height}`"
      role="group"
      :aria-label="`Carte : ${map.zones.length} zones`"
    >
      <image :href="map.image" :width="map.width" :height="map.height" />
      <polygon
        v-for="zone in map.zones"
        :key="zone.id"
        :points="zone.points.map(p => p.join(',')).join(' ')"
        class="zone"
        :class="{ selected: zone.id === selected }"
        tabindex="0"
        role="button"
        :aria-pressed="zone.id === selected"
        :aria-label="zone.name"
        @click="toggle(zone.id)"
        @keydown.enter.prevent="toggle(zone.id)"
        @keydown.space.prevent="toggle(zone.id)"
      >
        <title>{{ zone.name }}</title>
      </polygon>
    </svg>
    <div v-else class="empty">
      <span aria-hidden="true">🗺️</span>
      <p class="muted">Carte interactive à venir : zones et quartiers cliquables.</p>
    </div>
    <p v-if="selectedZone" class="muted small">
      Zone : <strong>{{ selectedZone.name }}</strong>
      <button type="button" class="secondary small-btn" @click="emit('select', null)">Toutes les zones</button>
    </p>
  </section>
</template>

<script setup>
// Carte d'un jeu (structure : catalog.json, map = { image, width, height, zones: [{ id, name, points }] }).
// Toucher une zone la selectionne : la checklist ne montre plus que ses elements.
import { computed } from 'vue'

const props = defineProps({
  map: { type: Object, required: true },
  selected: { type: String, default: null }
})
const emit = defineEmits(['select'])

const selectedZone = computed(() => props.map.zones.find(z => z.id === props.selected) ?? null)
const toggle = id => emit('select', id === props.selected ? null : id)
</script>

<style scoped>
.ac-map svg { width: 100%; height: auto; display: block; border-radius: 12px; }
.zone { fill: rgba(185, 28, 28, 0.08); stroke: rgba(185, 28, 28, 0.6); stroke-width: 2; cursor: pointer; }
.zone:hover, .zone:focus { fill: rgba(185, 28, 28, 0.25); outline: none; }
.zone.selected { fill: rgba(185, 28, 28, 0.4); stroke-width: 3; }
.empty {
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
  min-height: 160px; border: 2px dashed var(--border); border-radius: 12px; background: var(--surface-2);
}
.empty span { font-size: 36px; }
.empty p { margin: 0; text-align: center; }
.small { font-size: 14px; margin: 8px 0 0; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.small-btn { min-height: 36px; padding: 4px 10px; font-size: 14px; }
</style>
