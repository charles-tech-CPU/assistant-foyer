<template>
  <div class="page-head">
    <h2>Livres</h2>
    <PersonPicker />
  </div>
  <p v-if="personsError" class="error">{{ personsError }}</p>

  <template v-if="personId">
    <form class="form-row card" role="search" @submit.prevent="search">
      <label class="sr-only" for="book-search">Rechercher un livre</label>
      <input id="book-search" v-model="query" placeholder="Titre ou auteur…" maxlength="200" />
      <button type="submit" :disabled="searching || query.trim().length < 2">{{ searching ? 'Recherche…' : 'Rechercher' }}</button>
      <button type="button" class="secondary" @click="openManual()">Ajouter à la main</button>
    </form>
    <p v-if="searchError" class="error">{{ searchError }}</p>

    <form v-if="manual" class="card manual" @submit.prevent="addManual">
      <h3>Ajouter un livre</h3>
      <label>Titre <input v-model="manual.title" required maxlength="300" /></label>
      <label>Auteur <input v-model="manual.author" maxlength="200" /></label>
      <label>
        Couverture (adresse d'une image, facultatif)
        <input v-model="manual.coverUrl" type="url" maxlength="500" placeholder="Vide : cherchée sur Open Library" />
      </label>
      <label>
        Statut
        <select v-model="manual.status">
          <option v-for="s in STATUSES" :key="s.value" :value="s.value">{{ s.label }}</option>
        </select>
      </label>
      <div class="actions">
        <button type="submit" :disabled="adding || !manual.title.trim()">{{ adding ? 'Ajout…' : 'Ajouter' }}</button>
        <button type="button" class="secondary" @click="manual = null">Annuler</button>
      </div>
    </form>

    <section v-if="results" class="results" aria-label="Résultats de recherche">
      <div class="page-head">
        <h3>Résultats</h3>
        <button type="button" class="secondary" @click="results = null">Fermer</button>
      </div>
      <p v-if="!results.length" class="muted">
        Aucun résultat sur Open Library.
        <button type="button" class="link-btn" @click="openManual(query)">Ajouter « {{ query }} » à la main</button>
      </p>
      <div class="grid">
        <PosterCard v-for="r in results" :key="r.olKey" kind="LIVRE" :name="r.title" :poster-url="r.coverUrl" :type-label="r.author" :year="r.year">
          <span v-if="r.added" class="badge">{{ statusLabel(r.added) }}</span>
          <div v-else class="add">
            <button type="button" class="small-btn" :disabled="adding" @click="addResult(r, 'A_LIRE')">À lire</button>
            <button type="button" class="small-btn secondary" :disabled="adding" @click="addResult(r, 'LU')">Lu</button>
          </div>
        </PosterCard>
      </div>
    </section>

    <nav class="tabs" aria-label="Statut">
      <button
        v-for="s in STATUSES"
        :key="s.value"
        type="button"
        :class="{ active: s.value === status }"
        :aria-pressed="s.value === status"
        @click="status = s.value"
      >
        {{ s.label }}
      </button>
      <button type="button" class="ideas" :class="{ active: status === IDEAS }" :aria-pressed="status === IDEAS" @click="status = IDEAS">
        ✨ Idées pour toi
      </button>
    </nav>
    <p v-if="error" class="error">{{ error }}</p>

    <section v-if="status === IDEAS" aria-label="Idées de lecture">
      <p v-if="loadingIdeas" class="muted"><span class="spinner" aria-hidden="true"></span> Recherche d'idées d'après tes lectures…</p>
      <template v-else-if="ideas">
        <p v-if="!ideas.basedOn.length" class="muted">
          Note les livres que tu as lus (ou mets-en un « en cours ») : les idées viendront de tes propres goûts.
        </p>
        <template v-else>
          <p class="muted">D'après {{ ideas.basedOn.join(', ') }}.</p>
          <p v-if="!ideas.items.length" class="muted">Pas d'idée trouvée pour l'instant.</p>
          <div class="grid">
            <PosterCard v-for="r in ideas.items" :key="r.olKey" kind="LIVRE" :name="r.title" :poster-url="r.coverUrl" :type-label="r.author" :year="r.year">
              <span class="reason">{{ r.reason }}</span>
              <span v-if="r.added" class="badge">{{ statusLabel(r.added) }}</span>
              <button v-else type="button" class="small-btn" :disabled="adding" @click="addResult(r, 'A_LIRE')">À lire</button>
            </PosterCard>
          </div>
        </template>
      </template>
    </section>

    <p v-else-if="loaded && !books.length" class="muted">Rien ici pour l'instant : cherche un livre pour l'ajouter.</p>

    <div v-if="status !== IDEAS" class="grid">
      <PosterCard v-for="b in books" :key="b.id" kind="LIVRE" :name="b.title" :poster-url="b.coverUrl" :type-label="b.author">
        <label class="sr-only" :for="`status-${b.id}`">Statut de {{ b.title }}</label>
        <select :id="`status-${b.id}`" :value="b.status" class="small-select" @change="update(b, $event.target.value, b.rating)">
          <option v-for="s in STATUSES" :key="s.value" :value="s.value">{{ s.label }}</option>
        </select>
        <label class="sr-only" :for="`rating-${b.id}`">Note de {{ b.title }}</label>
        <select :id="`rating-${b.id}`" :value="b.rating ?? ''" class="small-select" @change="update(b, b.status, toRating($event.target.value))">
          <option value="">Pas de note</option>
          <option v-for="n in 11" :key="n - 1" :value="n - 1">{{ n - 1 }}/10</option>
        </select>
        <button type="button" class="small-btn danger" @click="remove(b)">Retirer</button>
      </PosterCard>
    </div>
  </template>
</template>

<script setup>
// Suivi de lecture par personne : a lire / en cours / lu, note sur 10 ; couverture via Open Library.
import { onMounted, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import PosterCard from '../components/PosterCard.vue'
import { loadPersons, personId } from '../media'
import api, { errorMessage } from '../services/api'

const STATUSES = [
  { value: 'A_LIRE', label: 'À lire' },
  { value: 'EN_COURS', label: 'En cours' },
  { value: 'LU', label: 'Lu' }
]
const statusLabel = value => STATUSES.find(s => s.value === value)?.label ?? ''
const toRating = value => (value === '' ? null : Number(value))

// Onglet des idees de lecture (pas un statut) : recommandations propres a la personne choisie.
const IDEAS = 'IDEES'
const ideas = ref(null)
const loadingIdeas = ref(false)

const status = ref('A_LIRE')
const books = ref([])
const loaded = ref(false)
const error = ref('')
const personsError = ref('')
const query = ref('')
const results = ref(null)
const searching = ref(false)
const searchError = ref('')
const adding = ref(false)
const manual = ref(null)

async function loadIdeas() {
  loadingIdeas.value = true
  ideas.value = null
  try {
    ideas.value = await api.getBookRecommendations(personId.value)
  } catch (e) {
    error.value = errorMessage(e, "Pas d'idée pour le moment, réessaie plus tard.")
  } finally {
    loadingIdeas.value = false
  }
}

async function load() {
  if (!personId.value) return
  error.value = ''
  if (status.value === IDEAS) return loadIdeas()
  try {
    books.value = await api.getBooks(personId.value, status.value)
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger la liste.')
  } finally {
    loaded.value = true
  }
}

async function search() {
  searching.value = true
  searchError.value = ''
  manual.value = null
  try {
    results.value = await api.searchBooks(query.value.trim())
  } catch (e) {
    searchError.value = errorMessage(e, 'Recherche impossible pour le moment.')
    openManual(query.value)
  } finally {
    searching.value = false
  }
}

function openManual(title = '') {
  manual.value = { title: title.trim(), author: '', coverUrl: '', status: status.value }
}

async function save(book, onDone) {
  adding.value = true
  searchError.value = ''
  try {
    const added = await api.addBook({ person: personId.value, ...book })
    onDone(added)
    // Autre onglet : le changer recharge la liste (watch) ; meme onglet : on recharge. Depuis les idees : on reste.
    if (status.value === IDEAS) return
    if (status.value === added.status) await load()
    else status.value = added.status
  } catch (e) {
    searchError.value = errorMessage(e, "Impossible d'ajouter ce livre.")
  } finally {
    adding.value = false
  }
}

const addResult = (r, newStatus) =>
  save({ title: r.title, author: r.author, coverUrl: r.coverUrl, olKey: r.olKey, status: newStatus }, added => {
    r.added = added.status
  })

const addManual = () =>
  save({ ...manual.value, coverUrl: manual.value.coverUrl.trim() || null }, () => {
    manual.value = null
  })

async function update(book, newStatus, rating) {
  error.value = ''
  try {
    const saved = await api.setBookStatus(book.id, personId.value, newStatus, rating)
    if (saved.status === status.value) Object.assign(book, saved)
    else books.value = books.value.filter(b => b.id !== book.id)
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'enregistrer.")
  }
}

async function remove(book) {
  error.value = ''
  try {
    await api.removeBook(book.id, personId.value)
    books.value = books.value.filter(b => b.id !== book.id)
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de retirer ce livre.')
  }
}

watch([personId, status], load)

onMounted(async () => {
  try {
    await loadPersons()
  } catch (e) {
    personsError.value = errorMessage(e, 'Impossible de lire les personnes du foyer.')
    return
  }
  await load()
})
</script>

<style scoped>
.manual { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px; }
.manual h3 { margin: 0; }
.manual label { display: flex; flex-direction: column; gap: 4px; font-weight: 600; }
.actions { display: flex; gap: 10px; }
.results { margin-bottom: 20px; }
.results h3 { margin: 8px 0; }
.tabs { display: flex; gap: 8px; flex-wrap: wrap; margin: 8px 0 12px; }
.tabs button { border-radius: 999px; padding: 8px 14px; min-height: 0; background: var(--surface-2); color: var(--text-muted); border-color: var(--border); }
.tabs button.active { background: var(--primary-soft); color: var(--primary); border-color: var(--primary); }
.reason { font-size: 13px; color: var(--primary); font-weight: 600; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 16px; }
.add { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
.small-btn { min-height: 40px; padding: 8px 10px; font-size: 14px; }
.small-select { min-height: 38px; padding: 4px 8px; font-size: 14px; }
.link-btn { background: none; border: none; color: var(--primary); padding: 0; min-height: 0; text-decoration: underline; font-weight: 600; }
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
