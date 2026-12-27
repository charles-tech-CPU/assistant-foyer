<template>
  <section class="ac-map" aria-label="Carte du jeu">
    <!-- Carte : l'image du jeu et ses zones cliquables (polygones en pixels de l'image) -->
    <svg
      v-if="map.width && map.height && map.zones.length"
      :class="{ schematic: !map.image }"
      :viewBox="`0 0 ${map.width} ${map.height}`"
      role="group"
      :aria-label="`Carte : ${map.zones.length} zones`"
    >
      <image v-if="map.image" :href="map.image" :width="map.width" :height="map.height" />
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
        <title>{{ zone.label || zone.name }}</title>
      </polygon>
      <!-- Carte schematique (pas d'image du jeu) : le nom de chaque zone, au centre -->
      <template v-if="!map.image">
        <text
          v-for="zone in map.zones"
          :key="`t-${zone.id}`"
          :x="center(zone)[0]"
          :y="center(zone)[1]"
          class="label"
          text-anchor="middle"
        >{{ zone.label || zone.name }}</text>
      </template>
    </svg>
    <div v-else class="empty">
      <span aria-hidden="true">🗺️</span>
      <p class="muted">Carte interactive à venir : zones et quartiers cliquables.</p>
    </div>
    <p v-if="map.note" class="muted small">{{ map.note }}</p>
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
// Centre approximatif d'une zone (moyenne des sommets), pour y ecrire son nom
const center = zone => [0, 1].map(i => zone.points.reduce((sum, p) => sum + p[i], 0) / zone.points.length)
</script>

<style scoped>
.ac-map svg { width: 100%; height: auto; display: block; border-radius: 12px; }
.zone { fill: rgba(185, 28, 28, 0.08); stroke: rgba(185, 28, 28, 0.6); stroke-width: 2; cursor: pointer; }
.zone:hover, .zone:focus { fill: rgba(185, 28, 28, 0.25); outline: none; }
.zone.selected { fill: rgba(185, 28, 28, 0.4); stroke-width: 3; }
.schematic { background: #f8f5ef; }
.schematic .zone { fill: rgba(185, 28, 28, 0.05); }
.label { font-size: 13px; font-weight: 700; fill: #3f1d1d; pointer-events: none; }
.empty {
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
  min-height: 160px; border: 2px dashed var(--border); border-radius: 12px; background: var(--surface-2);
}
.empty span { font-size: 36px; }
.empty p { margin: 0; text-align: center; }
.small { font-size: 14px; margin: 8px 0 0; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.small-btn { min-height: 36px; padding: 4px 10px; font-size: 14px; }
</style>
