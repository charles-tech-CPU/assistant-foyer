<template>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-else-if="!rows" class="muted">Chargement du Pokédex…</p>
  <template v-else>
    <p v-if="!detailed" class="card muted">
      Les niveaux et les pierres précises ne sont pas encore importés. Sur le serveur (environ une minute) :
      <code>docker exec assistant-foyer-backend python -m app.pokemon.importer --evolutions</code>
    </p>
    <div class="scroll" tabindex="0" role="region" aria-label="Tableau du Pokédex">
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

const sorted = computed(() => {
  const { key, up } = sort.value
  if (!key) return rows.value
  return [...rows.value].sort((a, b) => {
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
