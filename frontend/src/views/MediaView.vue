<template>
  <div class="page-head">
    <h2>Films, séries, jeux</h2>
    <PersonPicker :kind="kind" />
  </div>
  <p v-if="personsError" class="error">{{ personsError }}</p>

  <template v-if="personId">
    <nav class="tabs" aria-label="Type">
      <router-link v-for="k in KINDS" :key="k.value" :to="tabLink(k.value, status)" :class="{ active: k.value === kind }">
        {{ k.label }}
      </router-link>
    </nav>

    <!-- Reste a voir : en gros, le total puis le detail par annee de sortie. -->
    <section v-if="remaining" class="card remaining" aria-label="Reste à voir">
      <div class="remaining-total">
        <span class="big">{{ remaining.total }}</span>
        <span>
          <strong>{{ remainingUnit(remaining.total) }} à voir</strong>
          <span v-if="kind === 'SERIE' && remaining.titles" class="muted small">
            dans {{ remaining.titles }} série{{ remaining.titles > 1 ? 's' : '' }}
          </span>
        </span>
      </div>
      <ul v-if="remaining.byYear.length" class="years" aria-label="Par année de sortie">
        <li v-for="y in remaining.byYear" :key="y.year ?? 'inconnue'">
          <span class="count">{{ y.count }}</span>
          <span class="muted small">{{ y.year ?? 'Année inconnue' }}</span>
        </li>
      </ul>
    </section>

    <DiscoverSwipe
      v-if="discovering"
      :person="personId"
      :kind="kind"
      @close="stopDiscover"
      @changed="load"
    />

    <form class="form-row card" role="search" @submit.prevent="search">
      <label class="sr-only" for="media-search">Rechercher</label>
      <input id="media-search" v-model="query" :placeholder="searchPlaceholder" maxlength="100" />
      <button type="submit" :disabled="searching || !query.trim()">{{ searching ? 'Recherche…' : 'Rechercher' }}</button>
      <button v-if="!discovering" type="button" class="secondary" @click="discovering = true">Découvrir</button>
      <button
        type="button"
        class="secondary"
        :disabled="refreshing"
        title="Les fiches sont relues automatiquement chaque matin à 5h"
        @click="refreshAll"
      >
        {{ refreshing ? 'Mise à jour…' : '↻ Rafraîchir' }}
      </button>
    </form>
    <p v-if="searchError" class="error">{{ searchError }}</p>
    <p v-if="refreshInfo" class="muted" role="status">{{ refreshInfo }}</p>

    <section v-if="results" class="results" aria-label="Résultats de recherche">
      <div class="page-head">
        <h3>Résultats</h3>
        <button type="button" class="secondary" @click="results = null">Fermer</button>
      </div>
      <p v-if="!results.length" class="muted">Aucun résultat.</p>
      <div class="grid">
        <PosterCard
          v-for="r in results"
          :key="r.externalId"
          v-bind="r"
          :to="r.titleId ? `/a-regarder/${r.titleId}` : null"
        >
          <span v-if="r.status" class="badge">{{ statusLabel(kind, r.status) }}</span>
          <div v-else class="add">
            <button type="button" class="small-btn" :disabled="adding === r.externalId" @click="add(r, 'A_VOIR')">
              {{ wishLabel(kind) }}
            </button>
            <!-- Serie : coche tous les episodes sortis, l'etat (vue / terminee) est calcule. -->
            <button type="button" class="small-btn secondary" :disabled="adding === r.externalId" @click="add(r, 'VU')">
              {{ kind === 'SERIE' ? 'Déjà tout vu' : statusLabel(kind, 'VU') }}
            </button>
          </div>
        </PosterCard>
      </div>
    </section>

    <nav class="tabs status" aria-label="Statut">
      <router-link v-for="s in statusTabs(kind)" :key="s.value" :to="tabLink(kind, s.value)" :class="{ active: s.value === status }">
        {{ s.label }}
      </router-link>
    </nav>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="loaded && !titles.length" class="muted">Rien ici pour l'instant : utilise la recherche pour ajouter un titre.</p>

    <div :class="{ 'with-sort': sortable }">
      <!-- Series : tri par date de diffusion du prochain episode a voir, a cote de la liste. -->
      <aside v-if="sortable" class="card sort" aria-label="Tri de la liste">
        <strong>Prochain épisode à voir</strong>
        <button type="button" class="secondary small-btn" @click="toggleSort">
          {{ ascending ? '↑ Croissant' : '↓ Décroissant' }}
        </button>
        <span class="muted small">{{ ascending ? 'Le plus ancien d’abord' : 'Le plus récent d’abord' }}</span>
      </aside>

      <div class="list">
        <section v-for="group in groups" :key="group.name" class="group">
          <h3 v-if="group.name">{{ group.name }}</h3>
          <div class="grid">
            <PosterCard
              v-for="t in group.titles"
              :key="t.id"
              v-bind="t"
              :year="t.years || t.year"
              :to="`/a-regarder/${t.id}`"
              :count="t.remaining || 0"
              :count-label="t.remaining ? `${t.remaining} épisode${t.remaining > 1 ? 's' : ''} à voir` : ''"
            >
              <span v-if="t.progress" class="muted small">{{ t.progress.seen }} / {{ t.progress.total }} épisodes</span>
              <span v-if="t.nextToWatchDate" class="muted small">À voir depuis le {{ fullDate(t.nextToWatchDate) }}</span>
              <span v-if="t.nextEpisode" class="badge">Nouvel épisode le {{ shortDate(t.nextEpisode.date) }}</span>
              <span v-if="t.rating" class="muted small">Note : {{ t.rating }}/10</span>
              <span v-if="t.abandoned" class="muted small">Sinon : {{ statusLabel(kind, t.status).toLowerCase() }}</span>
            </PosterCard>
          </div>
        </section>
      </div>
    </div>
  </template>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import DiscoverSwipe from '../components/DiscoverSwipe.vue'
import PersonPicker from '../components/PersonPicker.vue'
import PosterCard from '../components/PosterCard.vue'
import { ensureMediaPerson, KINDS, loadPersons, personId, selectCharles, statusLabel, statusTabs, wishLabel } from '../media'
import api, { errorMessage } from '../services/api'

const route = useRoute()

// Onglets dans l'adresse : le retour depuis une fiche ramene au meme onglet.
const kind = computed(() => (KINDS.some(k => k.value === route.query.type) ? route.query.type : 'SERIE'))
const status = computed(() => (statusTabs(kind.value).some(s => s.value === route.query.statut) ? route.query.statut : 'A_VOIR'))
const tabLink = (type, statut) => ({ path: '/a-regarder', query: { type, statut } })

const titles = ref([])
const remaining = ref(null)
const loaded = ref(false)
const error = ref('')
const personsError = ref('')

const query = ref('')
const results = ref(null)
const searching = ref(false)
const searchError = ref('')
const adding = ref(null)

const discovering = ref(false)
const refreshing = ref(false)
const refreshInfo = ref('')

// Les fiches sont relues chaque matin a 5h ; ce bouton le fait tout de suite pour l'onglet affiche.
async function refreshAll() {
  refreshing.value = true
  refreshInfo.value = ''
  try {
    const r = await api.refreshTitles(kind.value)
    const plural = r.refreshed > 1 ? 's' : ''
    const failed = r.failed ? `, ${r.failed} sans réponse de la source` : ''
    refreshInfo.value = `${r.refreshed} fiche${plural} mise${plural} à jour${failed}.`
    await load()
  } catch (e) {
    refreshInfo.value = errorMessage(e, 'Mise à jour impossible pour le moment.')
  } finally {
    refreshing.value = false
  }
}

const searchPlaceholder = computed(() => ({
  FILM: 'Chercher un film…',
  SERIE: 'Chercher une série…',
  JEU: 'Chercher un jeu…'
})[kind.value])

// Series triees par date de diffusion du plus ancien episode pas encore vu. Dans les deux sens : d'abord celles
// dont la date est connue, puis celles dont TMDB ne donne pas la date, et a la fin celles qui sont a jour.
const SORT_KEY = 'series-tri'
const ascending = ref(localStorage.getItem(SORT_KEY) !== 'desc')
const sortable = computed(() => kind.value === 'SERIE' && titles.value.some(t => t.remaining))
const sortRank = t => {
  if (!t.remaining) return 2
  return t.nextToWatchDate ? 0 : 1
}
const sortedSeries = computed(() => [...titles.value].sort((a, b) => {
  const rank = sortRank(a) - sortRank(b)
  if (rank || sortRank(a)) return rank
  const order = a.nextToWatchDate.localeCompare(b.nextToWatchDate)
  return ascending.value ? order : -order
}))

function toggleSort() {
  ascending.value = !ascending.value
  localStorage.setItem(SORT_KEY, ascending.value ? 'asc' : 'desc')
}

// Jeux regroupes par licence (Zelda, Pokémon...) ; films et series en une seule grille.
const groups = computed(() => {
  if (kind.value === 'SERIE') return [{ name: '', titles: sortedSeries.value }]
  if (kind.value !== 'JEU') return [{ name: '', titles: titles.value }]
  const byName = new Map()
  for (const t of titles.value) {
    const name = t.franchise || 'Autres jeux'
    if (!byName.has(name)) byName.set(name, [])
    byName.get(name).push(t)
  }
  return [...byName].map(([name, list]) => ({ name, titles: list }))
    .sort((a, b) => (a.name === 'Autres jeux') - (b.name === 'Autres jeux') || a.name.localeCompare(b.name))
})

function remainingUnit(n) {
  const word = kind.value === 'SERIE' ? 'épisode' : 'film'
  return n > 1 ? `${word}s` : word
}

// Reste a voir (films, series) : relu avec la liste, apres chaque changement.
async function loadRemaining() {
  if (kind.value === 'JEU') {
    remaining.value = null
    return
  }
  try {
    remaining.value = await api.getRemaining(personId.value, kind.value)
  } catch {
    remaining.value = null // le compteur se fait discret si le serveur ne repond pas
  }
}

function shortDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })
}

function fullDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
}

async function load() {
  if (!personId.value) return
  error.value = ''
  void loadRemaining()
  try {
    titles.value = await api.getTitles(personId.value, kind.value, status.value)
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger la liste.')
  } finally {
    loaded.value = true
  }
}

async function search() {
  searching.value = true
  searchError.value = ''
  try {
    results.value = await api.searchTitles(personId.value, kind.value, query.value.trim())
  } catch (e) {
    searchError.value = errorMessage(e, 'Recherche impossible pour le moment.')
  } finally {
    searching.value = false
  }
}

async function add(result, newStatus) {
  adding.value = result.externalId
  searchError.value = ''
  try {
    const title = await api.addTitle(personId.value, kind.value, result.externalId, newStatus)
    Object.assign(result, { titleId: title.id, status: title.status })
    await load()
  } catch (e) {
    searchError.value = errorMessage(e, "Impossible d'ajouter ce titre.")
  } finally {
    adding.value = null
  }
}

// "Decouvrir" a la demande sur chaque onglet ; au premier passage sur l'onglet Films, il s'ouvre tout seul
// (une fois par personne et par appareil).
const firstVisitKey = () => `films-onboarding-${personId.value}`
function maybeDiscoverFilms() {
  if (kind.value !== 'FILM' || !personId.value || localStorage.getItem(firstVisitKey())) return
  localStorage.setItem(firstVisitKey(), 'propose')
  discovering.value = true
}
function stopDiscover() {
  discovering.value = false
  void load()
}

// Series : Charles seul ; declare avant le rechargement pour ne charger qu'une fois.
watch(kind, k => ensureMediaPerson(k))
watch([kind, status, personId], () => {
  results.value = null
  refreshInfo.value = ''
  void load()
})
watch([kind, personId], () => {
  discovering.value = false
  maybeDiscoverFilms()
})

onMounted(async () => {
  try {
    await loadPersons()
  } catch (e) {
    personsError.value = errorMessage(e, 'Impossible de lire les personnes du foyer (calendrier).')
    return
  }
  // Charles a l'ouverture ; pas au retour d'une fiche (on garde la personne choisie).
  if (!String(window.history.state?.back ?? '').startsWith('/a-regarder/')) selectCharles()
  ensureMediaPerson(kind.value)
  await load()
  maybeDiscoverFilms()
})
</script>

<style scoped>
.tabs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin: 8px 0 12px;
}
.tabs a {
  padding: 10px 16px;
  border-radius: 12px;
  font-weight: 600;
  color: var(--text-muted);
  background: var(--surface-2);
  border: 1px solid var(--border);
}
.tabs a.active {
  background: linear-gradient(135deg, var(--accent), color-mix(in srgb, var(--accent) 70%, #000));
  border-color: var(--accent);
  color: #fff;
  box-shadow: 0 6px 14px color-mix(in srgb, var(--accent) 35%, transparent);
}
.tabs.status a {
  border-radius: 999px;
  padding: 8px 14px;
}
.tabs.status a.active {
  background: color-mix(in srgb, var(--accent) 14%, #fff);
  color: color-mix(in srgb, var(--accent) 80%, #000);
  border-color: var(--accent);
  box-shadow: none;
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 16px;
}
.with-sort {
  display: grid;
  grid-template-columns: 190px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
.sort {
  position: sticky;
  top: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
@media (max-width: 760px) {
  .with-sort { grid-template-columns: minmax(0, 1fr); }
  .sort { position: static; flex-direction: row; flex-wrap: wrap; align-items: center; }
}
.results {
  margin-bottom: 20px;
}
.results h3,
.group h3 {
  margin: 8px 0;
}
.group {
  margin-bottom: 18px;
}
.add {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}
.small-btn {
  min-height: 40px;
  padding: 8px 10px;
  font-size: 14px;
}
.small {
  font-size: 14px;
}
.remaining {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 16px 28px;
  margin-bottom: 12px;
}
.remaining-total {
  display: flex;
  align-items: center;
  gap: 12px;
}
.remaining-total > span:last-child {
  display: flex;
  flex-direction: column;
}
.big {
  font-size: 56px;
  font-weight: 800;
  line-height: 1;
  color: var(--primary);
}
.years {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  list-style: none;
  margin: 0;
  padding: 0;
}
.years li {
  display: flex;
  flex-direction: column;
  align-items: center;
  min-width: 64px;
  padding: 6px 10px;
  border-radius: 12px;
  background: var(--surface-2);
  border: 1px solid var(--border);
}
.years .count {
  font-size: 24px;
  font-weight: 800;
  color: var(--primary);
}
.badge {
  align-self: flex-start;
  margin-top: 4px;
  font-size: 13px;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
  color: var(--primary);
  background: var(--primary-soft);
}
</style>
