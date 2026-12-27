<template>
  <ol class="dex-grid" :aria-label="`Pokédex : ${found.size} trouvés sur ${dex.length}`">
    <li
      v-for="id in dex"
      :key="id"
      class="slot"
      :class="{ found: found.has(id), missed: !found.has(id) && missed.has(id) }"
      :title="label(id)"
    >
      <img v-if="shown(id)" :src="sprite(shown(id).imageUrl)" :alt="shown(id).name" loading="lazy" />
      <span v-else class="ball" aria-hidden="true"></span>
      <span class="num">{{ id }}</span>
    </li>
  </ol>
</template>

<script setup>
// Grille facon Pokedex ("Toute une generation") : une case par numero, dans l'ordre du Pokedex national.
// Une Poke Ball au depart ; le sprite du Pokemon apparait a sa place des qu'il est nomme. A la fin, les
// oublies se devoilent en grise.
import { computed } from 'vue'

const props = defineProps({
  dex: { type: Array, required: true },
  foundList: { type: Array, default: () => [] },
  solution: { type: Array, default: () => [] }
})

const found = computed(() => new Map(props.foundList.map(p => [p.id, p])))
const missed = computed(() => new Map(props.solution.filter(p => !found.value.has(p.id)).map(p => [p.id, p])))
const shown = id => found.value.get(id) ?? missed.value.get(id) ?? null

// L'image officielle (grande) remplacee par le petit sprite du jeu quand elle vient de PokeAPI.
const sprite = url => (url ? url.replace('/other/official-artwork/', '/') : '')
const label = id => {
  const p = shown(id)
  if (!p) return `N° ${id}`
  return `N° ${id} : ${p.name}${found.value.has(id) ? '' : ' (oublié)'}`
}
</script>

<style scoped>
.dex-grid {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(56px, 1fr));
  gap: 4px;
}
.slot {
  position: relative;
  aspect-ratio: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: var(--surface-2);
  border: 1px solid var(--border);
}
.slot.found {
  background: var(--primary-soft);
  border-color: var(--primary);
}
.slot img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  image-rendering: pixelated;
}
.slot.missed img {
  filter: grayscale(1);
  opacity: 0.45;
}
.num {
  position: absolute;
  left: 3px;
  bottom: 1px;
  font-size: 10px;
  color: var(--text-muted);
  font-variant-numeric: tabular-nums;
}
/* Poke Ball neutre, en CSS : moitie haute, moitie basse, bande et bouton */
.ball {
  width: 44%;
  aspect-ratio: 1;
  border-radius: 50%;
  border: 2px solid #c9ced6;
  background:
    radial-gradient(circle at center, #fff 0 18%, #c9ced6 18% 30%, transparent 30%),
    linear-gradient(to bottom, #e3e6eb 0 44%, #c9ced6 44% 56%, #f4f5f7 56%);
}
</style>
