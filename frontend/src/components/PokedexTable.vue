<template>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-else-if="!rows" class="muted">Chargement du Pokédex…</p>
  <template v-else>
    <p v-if="!detailed" class="card muted">
      Les niveaux et les pierres précises ne sont pas encore importés. Sur le serveur (environ une minute) :
      <code>docker exec assistant-foyer-backend python -m app.pokemon.importer --evolutions</code>
    </p>
    <details class="card filters" :open="WIDE">
      <summary>Filtres</summary>
      <div v-for="f in FILTERS" :key="f.key" class="filter" role="group" :aria-label="f.label">
        <strong>{{ f.label }}</strong>
        <button
          v-for="o in options[f.key]"
          :key="o.value"
          type="button"
          class="chip"
          :class="{ on: chosen[f.key].includes(o.value) }"
          :style="chosen[f.key].includes(o.value) ? o.color : null"
          :aria-pressed="chosen[f.key].includes(o.value)"
          @click="toggle(f.key, o.value)"
        >{{ o.label }}</button>
      </div>
    </details>
    <div class="bar">
      <span class="muted" role="status">{{ sorted.length }} Pokémon sur {{ rows.length }}</span>
      <button type="button" class="secondary reset" :disabled="untouched" @click="reset">Réinitialiser</button>
    </div>
    <p v-if="!sorted.length" class="card muted">Aucun Pokémon ne correspond à ces filtres.</p>
    <div v-else class="scroll" tabindex="0" role="region" aria-label="Tableau du Pokédex">
      <table>
        <thead>
          <tr>
            <th v-for="c in COLUMNS" :key="c.key" scope="col" :aria-sort="ariaSort(c.key)">
              <button type="button" @click="sortBy(c.key)">
                {{ c.label }}<span class="arrow" aria-hidden="true">{{ arrow(c.key) }}</span>
              </button>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="p in sorted" :key="p.id" :style="COLORS[p.type1.value]">
            <td v-for="c in COLUMNS" :key="c.key" :class="{ number: c.format }">
              {{ c.format ? c.format(p[c.key]) : value(p, c.key) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </template>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import api, { errorMessage } from '../services/api'

const whole = n => String(n)
const decimal = n => n.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

// Dans l'ordre d'affichage ; format : colonne de nombres
const COLUMNS = [
  { key: 'name', label: 'Nom' },
  { key: 'generation', label: 'Génération', format: whole },
  { key: 'stage', label: "Stade d'évolution" },
  { key: 'type1', label: 'Type 1' },
  { key: 'type2', label: 'Type 2' },
  { key: 'evolution1', label: 'Évolution 1' },
  { key: 'evolution2', label: 'Évolution 2' },
  { key: 'hp', label: 'HP', format: whole },
  { key: 'attack', label: 'Attaque', format: whole },
  { key: 'sp_attack', label: 'Attaque Spéciale', format: whole },
  { key: 'defense', label: 'Défense', format: whole },
  { key: 'sp_defense', label: 'Défense Spéciale', format: whole },
  { key: 'speed', label: 'Vitesse', format: whole },
  { key: 'average', label: 'Moyenne', format: decimal },
  { key: 'height', label: 'Taille', format: n => `${decimal(n)} m` },
  { key: 'weight', label: 'Poids', format: n => `${decimal(n)} kg` },
  { key: 'status', label: 'Statut' }
]

const BLACK = '#000'
const WHITE = '#fff'
const COLORS = {
  fire: { background: '#ff9130', color: BLACK }, // orange
  water: { background: '#1d62d6', color: WHITE }, // bleu
  electric: { background: '#ffe600', color: BLACK }, // jaune electrique
  psychic: { background: '#d81b72', color: WHITE }, // rose vif
  dark: { background: '#000', color: WHITE }, // noir
  fighting: { background: '#c62828', color: WHITE }, // rouge
  poison: { background: '#8e24aa', color: WHITE }, // violet
  ground: { background: '#cda76a', color: BLACK }, // marron sable
  ice: { background: '#2fdcf2', color: BLACK }, // bleu cyan
  ghost: { background: '#43205f', color: WHITE }, // violet fonce
  normal: { background: '#ebdfc3', color: BLACK }, // beige
  grass: { background: '#4fb953', color: BLACK }, // vert
  flying: { background: '#5a72d4', color: WHITE }, // bleu ciel-indigo clair
  bug: { background: '#adb928', color: BLACK }, // vert olive-jaune
  rock: { background: '#75665a', color: WHITE }, // brun grisatre
  dragon: { background: '#2a1a8a', color: WHITE }, // indigo profond
  steel: { background: '#b3bac3', color: BLACK }, // gris metallise
  fairy: { background: '#f9c6dc', color: BLACK } // rose pale
}

const rows = ref(null)
const detailed = ref(true)
const error = ref('')
// Au depart (sort.key null) : l'ordre du Pokedex national
const sort = ref({ key: null, up: true })

const value = (p, key) => (key === 'type1' ? p.type1.label : p[key])
// "Base" se trie comme un 1er stade
const sortValue = (p, key) => (key === 'stage' && p.stage === 'Base' ? '1' : value(p, key))
// numeric : "Niveau 7" avant "Niveau 16"
const collator = new Intl.Collator('fr', { numeric: true, sensitivity: 'base' })

// Plusieurs choix par filtre (l'un OU l'autre) ; les filtres se cumulent (ET). of : valeurs d'un Pokemon a comparer
const FILTERS = [
  { key: 'generation', label: 'Génération', of: p => [p.generation] },
  { key: 'type', label: 'Type (1 ou 2)', of: p => [p.type1.label, p.type2] },
  { key: 'status', label: 'Statut', of: p => [p.status] }
]
const STATUSES = [
  'Légendaire', 'Starter', 'Fabuleux', 'Pikachu-like', 'Ultra-Chimère', 'Paradoxe', 'Pseudo-légendaire', 'Fossile', 'Bébé', ''
]
// Telephone : filtres replies au depart, pour voir le tableau
const WIDE = window.innerWidth > 640
const none = () => ({ generation: [], type: [], status: [] })
const chosen = ref(none())

const options = computed(() => {
  const types = new Map(rows.value.map(p => [p.type1.label, COLORS[p.type1.value]]))
  return {
    generation: [...new Set(rows.value.map(p => p.generation))].sort((a, b) => a - b).map(g => ({ value: g, label: g })),
    type: [...types].sort(([a], [b]) => collator.compare(a, b)).map(([t, color]) => ({ value: t, label: t, color })),
    status: STATUSES.map(s => ({ value: s, label: s || 'Sans statut' }))
  }
})

function toggle(key, option) {
  const list = chosen.value[key]
  chosen.value[key] = list.includes(option) ? list.filter(o => o !== option) : [...list, option]
}

const untouched = computed(() => !sort.value.key && FILTERS.every(f => !chosen.value[f.key].length))

function reset() {
  chosen.value = none()
  sort.value = { key: null, up: true }
}

const filtered = computed(() =>
  rows.value.filter(p =>
    FILTERS.every(({ key, of }) => !chosen.value[key].length || of(p).some(v => chosen.value[key].includes(v)))
  )
)

const sorted = computed(() => {
  const { key, up } = sort.value
  if (!key) return filtered.value
  return [...filtered.value].sort((a, b) => {
    const x = sortValue(a, key)
    const y = sortValue(b, key)
    // Les cases vides restent en bas dans les deux sens
    if (x === '' || y === '') return (x === '') - (y === '') || a.id - b.id
    const order = typeof x === 'number' ? x - y : collator.compare(x, y)
    return (up ? order : -order) || a.id - b.id
  })
})

function sortBy(key) {
  sort.value = { key, up: sort.value.key === key ? !sort.value.up : true }
}

function ariaSort(key) {
  if (sort.value.key !== key) return 'none'
  return sort.value.up ? 'ascending' : 'descending'
}

function arrow(key) {
  if (sort.value.key !== key) return '↕'
  return sort.value.up ? '▲' : '▼'
}

onMounted(async () => {
  try {
    const table = await api.getPokedexTable()
    detailed.value = table.detailed
    rows.value = table.pokemon
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger le Pokédex.')
  }
})
</script>

<style scoped>
.filters { margin-bottom: 12px; padding: 12px 16px; }
.filters summary { cursor: pointer; font-weight: 700; }
.filter { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 10px; }
.filter strong { flex: 0 0 110px; font-size: 14px; }
.chip {
  min-height: 36px;
  padding: 6px 12px;
  border: 2px solid var(--border);
  border-radius: 999px;
  background: #fff;
  box-shadow: none;
  color: var(--text);
  font-size: 14px;
}
.chip.on { border-color: var(--text); background: var(--primary); color: var(--on-primary); }
.bar { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 12px; }
.reset { min-height: 40px; padding: 8px 14px; font-size: 14px; }
@media (max-width: 640px) { .filter strong { flex-basis: 100%; } }
/* Le tableau est plus large que la page : il prend toute la fenetre et defile dans son cadre. */
.scroll {
  width: calc(100vw - 40px);
  margin-left: calc(50% - 50vw + 20px);
  max-height: 78vh;
  overflow: auto;
  border: 1px solid var(--border);
  border-radius: 12px;
}
table { border-collapse: separate; border-spacing: 0; width: 100%; font-size: 14px; }
th { position: sticky; top: 0; z-index: 2; padding: 0; background: var(--surface-2); border-bottom: 2px solid var(--border); }
th button {
  width: 100%;
  min-height: 44px;
  padding: 8px 10px;
  border: none;
  border-radius: 0;
  background: none;
  box-shadow: none;
  color: var(--text);
  font-size: 14px;
  font-weight: 700;
  text-align: left;
}
.arrow { margin-left: 6px; font-size: 11px; opacity: 0.7; }
td { padding: 7px 10px; border-bottom: 1px solid rgba(128, 128, 128, 0.45); min-width: 60px; }
td.number { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
td:nth-child(6), td:nth-child(7) { min-width: 170px; }
/* Le nom reste visible quand on defile vers la droite */
td:first-child { position: sticky; left: 0; z-index: 1; background: inherit; font-weight: 700; }
th:first-child { left: 0; z-index: 3; }
code { background: var(--surface-2); padding: 2px 6px; border-radius: 6px; }
</style>
