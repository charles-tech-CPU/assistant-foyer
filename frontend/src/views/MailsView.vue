<template>
  <div class="page-head">
    <h2>Mails</h2>
    <div v-if="state?.connected" class="actions">
      <button type="button" class="secondary" :disabled="sorting" @click="sort">
        {{ sorting ? 'Tri en cours… (quelques minutes)' : 'Trier maintenant' }}
      </button>
    </div>
  </div>
  <p v-if="notice" class="notice" role="status">{{ notice }}</p>
  <p v-if="error" class="error" role="alert">{{ error }}</p>

  <!-- Detail du tri qui vient d'etre lance -->
  <section v-if="lastSort?.length" class="card block" aria-label="Détail du tri">
    <h3>Ce tri</h3>
    <ul class="log">
      <li v-for="m in lastSort" :key="m.id">
        <strong :title="m.sender">{{ m.senderName }}</strong> : {{ m.subject }}
        <span class="arrow" aria-hidden="true">→</span>
        <span v-if="m.status === 'AUTO'" class="tag">🏷️ {{ m.label }}<template v-if="m.labelCreated"> (nouvelle)</template></span>
        <span v-else class="muted">à valider</span>
      </li>
    </ul>
  </section>

  <!-- Connexion -->
  <section class="card block" aria-label="Connexion Gmail">
    <h3>Connexion Gmail</h3>
    <p v-if="!state" class="muted">Chargement…</p>
    <p v-else-if="!state.configured" class="muted">
      Non configuré : GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET et GMAIL_REDIRECT_URI ne sont pas définis sur le serveur.
    </p>
    <template v-else>
      <p>
        <span class="dot" :class="state.connected ? 'on' : 'off'" aria-hidden="true"></span>
        <strong>{{ state.connected ? 'Connecté' : 'Non connecté' }}</strong>
        <span v-if="state.connected && state.email" class="muted"> · {{ state.email }}</span>
        <span v-if="state.connected && state.connectedAt" class="muted"> · depuis le {{ when(state.connectedAt) }}</span>
      </p>
      <p v-if="state.error" class="error">{{ state.error }}</p>
      <p v-if="!state.aiEnabled" class="muted">Le modèle local (Ollama) n'est pas configuré : pas de tri automatique.</p>
      <p v-if="state.lastRun && state.lastReport" class="muted">
        Dernier tri le {{ when(state.lastRun) }} : {{ state.lastReport.classified }} rangé(s),
        {{ state.lastReport.pending }} à valider<template v-if="state.lastReport.error"> · {{ state.lastReport.error }}</template>
      </p>
      <div class="row">
        <a v-if="!state.connected" class="button-link" :href="connectUrl">Connecter Gmail</a>
        <button v-else type="button" class="danger small" @click="disconnect">Déconnecter</button>
        <!-- Compte connecte avant la recherche d'emploi : il faut redonner l'accord, cette fois avec Drive -->
        <a v-if="state.connected && !state.driveGranted" class="button-link" :href="connectUrl">
          Autoriser aussi Google Drive (recherche d'emploi)
        </a>
      </div>
    </template>
  </section>

  <!-- Mails a valider -->
  <section v-if="state?.configured" aria-label="Mails à valider">
    <h3>À valider <span class="muted">({{ pending.length }})</span></h3>
    <p v-if="loaded && !pending.length" class="muted">Aucun mail en attente.</p>
    <datalist id="gmail-labels">
      <option v-for="name in labels" :key="name" :value="name"></option>
    </datalist>
    <ul class="mails">
      <li v-for="m in pending" :key="m.id" class="card mail">
        <div class="top">
          <strong :title="m.sender">{{ m.senderName }}</strong>
          <span v-if="m.receivedAt" class="muted">{{ when(m.receivedAt) }}</span>
        </div>
        <p class="subject">{{ m.subject }}</p>
        <p v-if="m.snippet" class="snippet muted">{{ m.snippet }}</p>
        <p class="why muted">
          <template v-if="m.suggestions.length">{{ m.suggestions.length > 1 ? 'Suggestions' : 'Suggestion' }} de l'IA</template>
          <template v-else>Pas de suggestion de l'IA</template>
          <template v-if="m.reason"> · {{ m.reason }}</template>
        </p>
        <!-- Valider une suggestion : etiquette appliquee dans Gmail, mail range (a la main), sorti de la file. -->
        <ul v-if="m.suggestions.length" class="suggestions" :aria-label="`Suggestions pour « ${m.subject} »`">
          <li v-for="s in m.suggestions" :key="s">
            <span class="tag">🏷️ {{ s }}</span>
            <span v-if="!labels.includes(s)" class="muted small">(nouvelle)</span>
            <button
              type="button"
              class="validate"
              :disabled="busy === m.id"
              :aria-label="`Valider l'étiquette ${s}`"
              @click="file(m, s)"
            >
              ✓ Valider
            </button>
          </li>
        </ul>
        <form class="custom" @submit.prevent="file(m, typed[m.id])">
          <label class="sr-only" :for="`label-${m.id}`">Autre étiquette</label>
          <input
            :id="`label-${m.id}`"
            v-model="typed[m.id]"
            list="gmail-labels"
            maxlength="40"
            placeholder="Autre étiquette (existante ou nouvelle)"
          />
          <button type="submit" class="secondary" :disabled="busy === m.id || !(typed[m.id] || '').trim()">Ranger</button>
          <button type="button" class="secondary" :disabled="busy === m.id" @click="leave(m)">Laisser tel quel</button>
        </form>
      </li>
    </ul>
  </section>

  <!-- Historique des mails ranges -->
  <section v-if="state?.configured" class="history" aria-label="Historique des mails rangés">
    <h3>Historique <span class="muted">({{ history.total }})</span></h3>
    <form class="search" role="search" @submit.prevent="loadHistory()">
      <label class="sr-only" for="history-search">Rechercher</label>
      <input id="history-search" v-model="search" type="search" placeholder="Expéditeur, objet ou étiquette" />
      <button type="submit" class="secondary">Rechercher</button>
    </form>
    <p v-if="historyLoaded && !history.items.length" class="muted">
      {{ searched ? 'Aucun mail ne correspond.' : 'Aucun mail rangé pour le moment.' }}
    </p>
    <ul v-if="history.items.length" class="log card">
      <li v-for="m in history.items" :key="m.id">
        <span class="muted date">{{ when(m.classifiedAt || m.processedAt) }}</span>
        <strong :title="m.sender">{{ m.senderName }}</strong> : {{ m.subject }}
        <span class="arrow" aria-hidden="true">→</span>
        <span v-if="m.label" class="tag">🏷️ {{ m.label }}</span>
        <span v-else class="muted">laissé tel quel</span>
        <span v-if="m.status === 'VALIDE'" class="muted"> (à la main)</span>
      </li>
    </ul>
    <button v-if="history.items.length < history.total" type="button" class="secondary" @click="loadHistory(true)">
      Voir plus
    </button>
  </section>
</template>

<script setup>
// Tri des mails Gmail : connexion (OAuth), tri du matin (ou a la demande) et mails que l'IA n'a pas ose ranger.
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api, { errorMessage } from '../services/api'

const RESULTS = {
  connecte: 'Gmail est connecté.',
  refuse: "Connexion annulée : l'autorisation n'a pas été donnée.",
  erreur: 'La connexion à Gmail a échoué. Réessaie.'
}

const route = useRoute()
const router = useRouter()
const state = ref(null)
const pending = ref([])
const labels = ref([])
const typed = reactive({})
const loaded = ref(false)
const sorting = ref(false)
const busy = ref(null)
const error = ref('')
const notice = ref('')
const lastSort = ref(null)
const history = ref({ total: 0, items: [] })
const historyLoaded = ref(false)
const search = ref('')
const searched = ref('')
const HISTORY_PAGE = 50

const connectUrl = computed(() => api.gmailConnectUrl(`${window.location.origin}/mails`))

function when(iso) {
  const d = new Date(iso)
  return `${d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long' })} à ${iso.slice(11, 16).replace(':', 'h')}`
}

async function load() {
  error.value = ''
  try {
    state.value = await api.getGmailStatus()
    if (state.value.configured) {
      pending.value = await api.getPendingMails()
      await loadHistory()
    }
    // Les etiquettes ne servent qu'a valider : pas d'erreur bloquante si Gmail ne repond pas.
    labels.value = state.value.connected ? await api.getGmailLabels().catch(() => []) : []
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger la page.')
  } finally {
    loaded.value = true
  }
}

// more : page suivante de la meme recherche ; sinon nouvelle recherche (texte du champ).
async function loadHistory(more = false) {
  if (!more) searched.value = search.value.trim()
  try {
    const params = { limit: HISTORY_PAGE, offset: more ? history.value.items.length : 0 }
    if (searched.value) params.q = searched.value
    const page = await api.getMailHistory(params)
    history.value = more ? { total: page.total, items: [...history.value.items, ...page.items] } : page
  } catch (e) {
    error.value = errorMessage(e, "Impossible de charger l'historique.")
  } finally {
    historyLoaded.value = true
  }
}

async function sort() {
  sorting.value = true
  error.value = ''
  notice.value = ''
  try {
    const report = await api.sortMails()
    if (report.error) error.value = report.error
    notice.value = `${report.seen} mail(s) lu(s) : ${report.classified} rangé(s), ${report.pending} à valider.`
    lastSort.value = report.mails ?? []
    await load()
  } catch (e) {
    error.value = errorMessage(e, 'Tri impossible pour le moment.')
  } finally {
    sorting.value = false
  }
}

async function decide(mail, action) {
  busy.value = mail.id
  error.value = ''
  notice.value = ''
  try {
    const done = await action()
    pending.value = pending.value.filter(m => m.id !== mail.id)
    notice.value = done.label ? `« ${mail.subject} » rangé dans ${done.label}.` : `« ${mail.subject} » laissé tel quel.`
    await loadHistory()
    if (done.label && !labels.value.includes(done.label)) labels.value = [...labels.value, done.label].sort((a, b) => a.localeCompare(b, 'fr'))
    if (state.value) state.value.pending = pending.value.length
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'enregistrer ce choix.")
    if (e.response?.status === 409) await load()
  } finally {
    busy.value = null
  }
}

async function file(mail, label) {
  const name = (label || '').trim()
  if (name) await decide(mail, () => api.fileMail(mail.id, name))
}
const leave = mail => decide(mail, () => api.leaveMail(mail.id))

async function disconnect() {
  try {
    await api.disconnectGmail()
    await load()
  } catch (e) {
    error.value = errorMessage(e, 'Déconnexion impossible pour le moment.')
  }
}

onMounted(async () => {
  // Retour de Google : ?gmail=connecte|refuse|erreur, retire de l'adresse ensuite.
  const result = route.query.gmail
  if (result) router.replace({ path: '/mails' })
  await load()
  // Apres load(), qui efface les erreurs precedentes.
  if (result === 'connecte') notice.value = RESULTS.connecte
  else if (result) error.value = RESULTS[result] ?? RESULTS.erreur
})
</script>

<style scoped>
.block { margin: 12px 0 20px; }
.block h3 { margin: 0 0 8px; }
.block p { margin: 6px 0; }
.row { margin-top: 10px; }
.dot { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; }
.dot.on { background: var(--success); }
.dot.off { background: #9ca3af; }
.notice { padding: 10px 14px; border-radius: 10px; background: #f0fdf4; border: 1px solid #bbf7d0; }
.button-link {
  display: inline-block;
  padding: 10px 18px;
  border-radius: 12px;
  background: var(--accent);
  color: #fff;
  font-weight: 700;
  text-decoration: none;
}
button.small { min-height: 36px; padding: 6px 12px; font-size: 14px; }
.mails { list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px; }
.mail p { margin: 6px 0; }
.top { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
.subject { font-weight: 600; }
.snippet { font-size: 14px; line-height: 1.4; }
.why { font-size: 13px; }
.suggestions { list-style: none; padding: 0; margin: 8px 0; display: flex; flex-direction: column; gap: 6px; }
.suggestions li { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.small { font-size: 13px; }
.validate {
  min-height: 34px;
  padding: 4px 12px;
  font-size: 14px;
  font-weight: 700;
  border-radius: 999px;
  border: 1px solid var(--success);
  background: var(--success);
  color: #fff;
}
.validate:disabled { opacity: 0.6; }
.custom { display: flex; flex-wrap: wrap; gap: 8px; align-items: stretch; }
.custom input { flex: 1 1 220px; }
.log { list-style: none; padding: 0; margin: 0; }
.log li { padding: 6px 0; border-bottom: 1px solid #e5e7eb; line-height: 1.4; overflow-wrap: anywhere; }
.log li:last-child { border-bottom: none; }
.log .date { display: inline-block; min-width: 9em; font-size: 13px; }
.arrow { margin: 0 4px; color: #6b7280; }
.tag { font-weight: 600; white-space: nowrap; }
.history { margin-top: 24px; }
.history .log.card { margin: 10px 0; }
.search { display: flex; flex-wrap: wrap; gap: 8px; }
.search input { flex: 1 1 220px; }
.custom button { flex: 0 0 auto; min-height: 40px; padding: 6px 12px; font-size: 14px; }
</style>
