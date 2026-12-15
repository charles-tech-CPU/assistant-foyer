<template>
  <div class="job-page">
    <div class="head">
      <h2>Emploi</h2>
      <div v-if="state?.configured" class="sync muted">
        <span>{{ state.lastSync ? `Mis à jour le ${when(state.lastSync)}` : 'Jamais mis à jour' }}</span>
        <button type="button" class="secondary" :disabled="busy" @click="sync">{{ busy ? 'Mise à jour…' : 'Mettre à jour' }}</button>
      </div>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="state?.error" class="error">{{ state.error }}</p>

    <p v-if="state && !state.configured" class="notice">
      Fonctionnalité non configurée : l'adresse du tableau (JOBSEARCH_SHEET_URL) n'est pas définie sur le serveur.
    </p>

    <section class="block" aria-label="CV">
      <h3>{{ state?.personName ? `CV de ${state.personName}` : 'CV' }}</h3>
      <p v-if="cv?.available" class="muted">
        <a :href="api.cvUrl()" target="_blank" rel="noopener">{{ cv.filename }}</a>
        <template v-if="cv.uploadedAt"> · envoyé le {{ when(cv.uploadedAt) }}</template>
      </p>
      <p v-else class="muted">Aucun CV pour le moment.</p>
      <label class="upload">
        <span>{{ cv?.available ? 'Remplacer le CV' : 'Envoyer le CV' }}</span>
        <input type="file" accept=".pdf,.doc,.docx,.odt" :disabled="uploading" @change="upload" />
      </label>
      <p v-if="uploading" class="muted">Envoi…</p>
    </section>

    <template v-if="state?.configured">
      <div class="filters" role="group" aria-label="Filtrer">
        <button
          v-for="f in FILTERS"
          :key="f.value"
          type="button"
          class="secondary"
          :class="{ on: filter === f.value }"
          :aria-pressed="filter === f.value"
          @click="filter = f.value"
        >
          {{ f.label }} <span class="muted">({{ count(f.value) }})</span>
        </button>
      </div>
      <p v-if="loaded && !shown.length" class="muted">Aucune offre ici.</p>

      <ul class="offers">
        <li v-for="o in shown" :key="o.id" class="offer">
          <div class="top">
            <div>
              <strong>{{ o.jobTitle || 'Poste sans intitulé' }}</strong>
              <span class="muted"> — {{ o.company || 'Entreprise inconnue' }}</span>
            </div>
            <a v-if="o.link" :href="o.link" target="_blank" rel="noopener noreferrer">Voir l'offre ↗</a>
          </div>
          <p class="facts muted">
            {{ [o.location, o.contract, o.platform, o.searchDate && `recherche du ${o.searchDate}`].filter(Boolean).join(' · ') }}
          </p>
          <p v-if="o.mission" class="mission">{{ o.mission }}</p>
          <p class="sheet">
            <span class="label">Réponse (tableau) :</span> {{ o.sheetStatus || '—' }}
            <template v-if="o.appliedDate"> · candidature du {{ o.appliedDate }}</template>
            <template v-if="o.sheetNotes"> · {{ o.sheetNotes }}</template>
          </p>
          <div class="local">
            <div class="states" role="group" :aria-label="`Suivi de ${o.jobTitle || 'cette offre'}`">
              <button
                v-for="s in LOCAL"
                :key="s.value"
                type="button"
                class="secondary state"
                :class="[{ on: (o.localStatus || '') === s.value }, s.css]"
                :aria-pressed="(o.localStatus || '') === s.value"
                @click="save(o, { localStatus: s.value })"
              >
                {{ s.label }}
              </button>
            </div>
            <label class="sr-only" :for="`notes-${o.id}`">Notes</label>
            <textarea
              :id="`notes-${o.id}`"
              v-model="o.localNotes"
              rows="2"
              maxlength="5000"
              placeholder="Notes…"
              @change="save(o, { localNotes: o.localNotes })"
            ></textarea>
          </div>
        </li>
      </ul>
    </template>
  </div>
</template>

<script setup>
// Page discrete (hors navigation) : suivi des offres d'emploi lues dans un Google Sheet tenu ailleurs,
// avec un suivi local (statut, notes) et le CV. Style sobre, volontairement.
import { computed, onMounted, ref } from 'vue'
import api, { errorMessage } from '../services/api'

const LOCAL = [
  { value: '', label: 'Non traité', css: '' },
  { value: 'candidature envoyée', label: 'Candidature envoyée', css: 'sent' },
  { value: 'pas intéressée', label: 'Pas intéressée', css: 'no' }
]
const FILTERS = [{ value: 'all', label: 'Toutes' }, ...LOCAL]

const state = ref(null)
const offers = ref([])
const cv = ref(null)
const loaded = ref(false)
const busy = ref(false)
const uploading = ref(false)
const error = ref('')
const filter = ref('all')

const matches = (o, f) => f === 'all' || (o.localStatus || '') === f
const shown = computed(() => offers.value.filter(o => matches(o, filter.value)))
const count = f => offers.value.filter(o => matches(o, f)).length

function when(iso) {
  const d = new Date(iso)
  return `${d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })} à ${iso.slice(11, 16).replace(':', 'h')}`
}

async function load() {
  error.value = ''
  try {
    const [st, list, info] = await Promise.all([api.getJobStatus(), api.getJobOffers(), api.getCvInfo()])
    state.value = st
    offers.value = list
    cv.value = info
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger la page.')
  } finally {
    loaded.value = true
  }
}

async function sync() {
  busy.value = true
  try {
    state.value = await api.syncJobs()
    offers.value = await api.getJobOffers()
  } catch (e) {
    error.value = errorMessage(e, 'Mise à jour impossible pour le moment.')
  } finally {
    busy.value = false
  }
}

async function save(offer, changes) {
  error.value = ''
  try {
    Object.assign(offer, await api.updateJobOffer(offer.id, changes))
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'enregistrer.")
  }
}

async function upload(event) {
  const file = event.target.files?.[0]
  if (!file) return
  uploading.value = true
  error.value = ''
  try {
    cv.value = { available: true, ...(await api.uploadCv(file)) }
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'envoyer le CV.")
  } finally {
    uploading.value = false
    event.target.value = ''
  }
}

onMounted(load)
</script>

<style scoped>
/* Sobre et neutre : pas de couleurs vives ni de relief ici. */
.job-page { --accent: #64748b; max-width: 860px; margin: 0 auto; }
.head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.head h2 { margin: 8px 0; font-size: 22px; color: var(--text); }
.sync { display: flex; align-items: center; gap: 10px; font-size: 14px; }
button { box-shadow: none; background: #fff; }
button:hover:not(:disabled) { transform: none; filter: none; }
.notice { padding: 14px 16px; border: 1px solid var(--border); border-radius: 10px; background: #fff; }
.block { border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; background: #fff; margin: 12px 0 16px; }
.block h3 { margin: 0 0 6px; font-size: 16px; }
.block p { margin: 4px 0; }
.upload { display: inline-flex; flex-direction: column; gap: 6px; font-weight: 600; font-size: 14px; margin-top: 6px; }
.upload input { min-height: 0; padding: 6px; box-shadow: none; }
.filters { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.filters button { min-height: 36px; padding: 6px 12px; font-size: 14px; font-weight: 600; }
.filters button.on { border-color: #475569; color: #1e293b; background: #f1f5f9; }
.offers { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 10px; }
.offer { border: 1px solid var(--border); border-radius: 10px; padding: 12px 16px; background: #fff; }
.top { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.top a { color: #334155; font-weight: 600; white-space: nowrap; }
.offer p { margin: 6px 0; }
.facts { font-size: 14px; }
.mission { font-size: 15px; line-height: 1.45; }
.sheet { font-size: 14px; }
.label { font-weight: 600; }
.local { display: flex; flex-direction: column; gap: 8px; margin-top: 8px; }
.states { display: flex; flex-wrap: wrap; gap: 6px; }
.state { min-height: 34px; padding: 4px 12px; font-size: 13px; font-weight: 600; border-radius: 999px; }
.state.on { border-color: #475569; background: #f1f5f9; color: #1e293b; }
.state.sent.on { border-color: #15803d; background: #f0fdf4; color: #166534; }
.state.no.on { border-color: #9ca3af; background: #f3f4f6; color: #4b5563; }
textarea { min-height: 0; font-size: 14px; padding: 8px 10px; box-shadow: none; }
</style>
