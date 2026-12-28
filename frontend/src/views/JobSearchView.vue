<template>
  <div class="job-page">
    <div class="head">
      <h2>Recherche d'emploi<template v-if="state?.personName"> de {{ state.personName }}</template></h2>
      <div v-if="state?.configured" class="sync muted">
        <span>{{ state.lastSync ? `Mis à jour le ${when(state.lastSync)}` : 'Jamais mis à jour' }}</span>
        <button type="button" class="secondary" :disabled="busy" @click="sync">{{ busy ? 'Mise à jour…' : 'Mettre à jour' }}</button>
      </div>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="state?.error" class="error">{{ state.error }}</p>

    <p v-if="state && !state.configured" class="notice">
      Fonctionnalité non configurée : ni Gmail (pour lire Google Drive), ni JOBSEARCH_SHEET_URL sur le serveur.
    </p>
    <p v-if="state?.configured && !state.driveGranted" class="notice">
      Pour lire les deux recherches sur Google Drive, <router-link to="/mails">autorise Drive dans l'onglet Mails</router-link>.
    </p>
    <p v-if="sheets.length" class="muted small">Lu : {{ sheets.join(' · ') }}. Rien n'est jamais écrit dans les tableaux.</p>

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
      <div class="filters" role="group" aria-label="Filtrer par recherche">
        <button
          v-for="f in originFilters"
          :key="f.value"
          type="button"
          class="secondary"
          :class="{ on: origin === f.value }"
          :aria-pressed="origin === f.value"
          @click="origin = f.value"
        >
          {{ f.label }} <span class="muted">({{ count(f.value, status) }})</span>
        </button>
      </div>
      <div class="filters" role="group" aria-label="Filtrer par statut">
        <button
          v-for="f in statusFilters"
          :key="f.value"
          type="button"
          class="secondary"
          :class="{ on: status === f.value }"
          :aria-pressed="status === f.value"
          @click="status = f.value"
        >
          <span v-if="statusClass(f.value)" class="dot" :class="statusClass(f.value)" aria-hidden="true"></span>
          {{ f.label }} <span class="muted">({{ count(origin, f.value) }})</span>
        </button>
      </div>
      <p v-if="loaded && !shown.length" class="muted">Aucune offre ici.</p>

      <ul class="offers">
        <li v-for="o in shown" :key="o.id" class="offer" :class="statusClass(statusOf(o))">
          <div class="top">
            <div>
              <span v-if="o.origin" class="origin">{{ originLabel(o.origin) }}</span>
              <strong>{{ o.jobTitle || 'Poste sans intitulé' }}</strong>
              <span class="muted"> — {{ o.company || 'Entreprise inconnue' }}</span>
            </div>
            <a v-if="o.link" :href="o.link" target="_blank" rel="noopener noreferrer">Voir l'offre ↗</a>
          </div>
          <p class="facts muted">
            {{ [o.location, o.contract, o.platform, o.searchDate && `recherche du ${o.searchDate}`].filter(Boolean).join(' · ') }}
          </p>
          <p v-if="o.salary || o.schedule" class="facts">
            <template v-if="o.salary"><span class="label">Salaire :</span> {{ o.salary }}</template>
            <template v-if="o.salary && o.schedule"> · </template>
            <template v-if="o.schedule"><span class="label">Horaires :</span> {{ o.schedule }}</template>
          </p>
          <p v-if="o.mission" class="mission">{{ o.mission }}</p>
          <p v-if="o.address || o.contactEmail || o.contactPhone" class="facts">
            <span class="label">Contact :</span>
            {{ [o.address, o.contactEmail, o.contactPhone].filter(Boolean).join(' · ') }}
          </p>
          <!-- Colonnes propres a un des tableaux, gardees telles quelles -->
          <p v-for="(value, name) in o.extra" :key="name" class="facts">
            <span class="label">{{ name }} :</span> {{ value }}
          </p>
          <p class="sheet">
            <span class="label">Réponse (tableau) :</span> {{ o.sheetStatus || '—' }}
            <template v-if="o.appliedDate"> · candidature du {{ o.appliedDate }}</template>
            <template v-if="o.sheetNotes"> · {{ o.sheetNotes }}</template>
          </p>
          <div class="local">
            <label class="status">
              <span class="label">Statut</span>
              <select
                :value="statusOf(o)"
                :class="statusClass(statusOf(o))"
                @change="save(o, { localStatus: $event.target.value })"
              >
                <option v-for="s in statuses" :key="s" :value="s">{{ capitalize(s) }}</option>
              </select>
            </label>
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
// Suivi des offres repérées par les deux recherches automatiques (Google Sheets QSE et autre secteur, lus sur Drive,
// jamais modifies) : statut et notes gardes dans l'appli, CV. Style sobre, volontairement.
import { computed, onMounted, ref } from 'vue'
import api, { errorMessage } from '../services/api'

const DEFAULT_STATUS = 'à postuler'
// Code couleur : une classe par statut (LOCAL_STATUSES cote backend), couleurs definies dans le style.
const STATUS_CLASSES = {
  'à postuler': 's-apply',
  'à vérifier manuellement': 's-check',
  'candidaté': 's-sent',
  'entretien obtenu': 's-interview',
  'refusé': 's-refused',
  'sans réponse': 's-silent',
  'poste pourvu ou clos': 's-closed',
  'pas intéressée': 's-no'
}

const state = ref(null)
const offers = ref([])
const cv = ref(null)
const loaded = ref(false)
const busy = ref(false)
const uploading = ref(false)
const error = ref('')
const origin = ref('all')
const status = ref('all')

const statuses = computed(() => state.value?.statuses ?? [DEFAULT_STATUS])
const originFilters = computed(() => [{ value: 'all', label: 'Toutes les recherches' }, ...(state.value?.origins ?? [])])
const statusFilters = computed(() => [
  { value: 'all', label: 'Tous les statuts' },
  ...statuses.value.map(s => ({ value: s, label: capitalize(s) }))
])
const sheets = computed(() => Object.values(state.value?.sheets ?? {}))
const originLabel = value => state.value?.origins?.find(o => o.value === value)?.label ?? value
const statusOf = o => o.localStatus || DEFAULT_STATUS
const capitalize = s => s.charAt(0).toUpperCase() + s.slice(1)
const statusClass = s => STATUS_CLASSES[s] ?? ''

const matches = (o, byOrigin, byStatus) =>
  (byOrigin === 'all' || o.origin === byOrigin) && (byStatus === 'all' || statusOf(o) === byStatus)
const shown = computed(() => offers.value.filter(o => matches(o, origin.value, status.value)))
const count = (byOrigin, byStatus) => offers.value.filter(o => matches(o, byOrigin, byStatus)).length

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
  // Les recherches automatiques ont peut-etre ajoute des offres : relecture des tableaux a chaque ouverture.
  if (state.value?.configured) await sync()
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
/* Sobre et neutre, sans relief : seules les couleurs de statut ressortent. */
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
.status { display: flex; align-items: center; gap: 8px; font-size: 14px; }
.status select { min-height: 36px; padding: 4px 10px; font-size: 14px; font-weight: 600; border-radius: 999px; }
/* Code couleur des statuts : liseré de la carte, menu du statut et pastille des filtres. */
.s-apply { --status: #2563eb; --on-status: #fff; }
.s-check { --status: #f59e0b; --on-status: #451a03; }
.s-sent { --status: #7c3aed; --on-status: #fff; }
.s-interview { --status: #22c55e; --on-status: #052e16; }
.s-refused { --status: #dc2626; --on-status: #fff; }
.s-silent { --status: #d1d5db; --on-status: #374151; }
.s-closed { --status: #4b5563; --on-status: #fff; }
.s-no { --status: #d6bf9c; --on-status: #4a3520; }
.offer[class*='s-'] { border-left: 6px solid var(--status); }
.status select[class*='s-'] { border-color: var(--status); background-color: var(--status); color: var(--on-status); }
.status option { background: #fff; color: var(--text); }
.dot { display: inline-block; width: 11px; height: 11px; margin-right: 4px; border-radius: 50%; background: var(--status); }
.origin {
  display: inline-block; margin-right: 6px; padding: 1px 8px; border-radius: 6px;
  font-size: 12px; font-weight: 700; background: #f1f5f9; color: #334155; border: 1px solid var(--border);
}
.small { font-size: 13px; }
textarea { min-height: 0; font-size: 14px; padding: 8px 10px; box-shadow: none; }
</style>
