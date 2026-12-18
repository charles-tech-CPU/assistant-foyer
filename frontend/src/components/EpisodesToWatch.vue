<template>
  <p v-if="error" class="error">{{ error }}</p>
  <section v-else-if="data?.total" class="card episodes" aria-labelledby="episodes-title">
    <h3 id="episodes-title">Épisodes à voir <span class="muted">({{ data.total }})</span></h3>
    <p v-if="data.undated" class="muted note">
      {{ data.undated }} épisode{{ data.undated > 1 ? 's' : '' }} sans date connue, en fin de liste : le bouton « ↻ Rafraîchir »
      va la chercher.
    </p>
    <div class="scroll">
      <table>
        <thead>
          <tr><th scope="col">Date</th><th scope="col">Série</th><th scope="col">Épisode</th></tr>
        </thead>
        <tbody>
          <tr v-for="e in data.items" :key="`${e.series}-${e.season}-${e.episode}`">
            <td class="date">{{ e.date ? day(e.date) : 'Date inconnue' }}</td>
            <td><strong>{{ e.series }}</strong></td>
            <td><span class="muted">S{{ e.season }} É{{ e.episode }}</span><template v-if="e.name"> · {{ e.name }}</template></td>
          </tr>
        </tbody>
      </table>
    </div>
    <nav v-if="data.pages > 1" class="pager" aria-label="Pages des épisodes à voir">
      <button type="button" class="secondary" :disabled="busy || data.page <= 1" @click="load(data.page - 1)">← Précédente</button>
      <span>Page {{ data.page }} / {{ data.pages }}</span>
      <button type="button" class="secondary" :disabled="busy || data.page >= data.pages" @click="load(data.page + 1)">Suivante →</button>
    </nav>
  </section>
  <p v-else-if="data && status === 'VU'" class="muted episodes">
    Aucun épisode à voir ici : une série est « Vue » quand tous ses épisodes sortis sont vus. Dès qu’un nouvel épisode
    sort, elle repasse dans « En cours », avec lui.
  </p>
</template>

<script setup>
// Les episodes sortis pas encore vus des series d'un onglet, par date de diffusion : pour information.
import { ref, watch } from 'vue'
import api, { errorMessage } from '../services/api'

const props = defineProps({
  person: { type: Number, required: true },
  status: { type: String, required: true }, // EN_COURS ou VU
  version: { type: Number, default: 0 } // change quand la liste est a relire
})

const data = ref(null)
const busy = ref(false)
const error = ref('')
let latest = 0 // seule la derniere demande compte

const day = iso => new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })

async function load(page) {
  const request = ++latest
  busy.value = true
  try {
    const found = await api.getEpisodesToWatch(props.person, props.status, page)
    if (request !== latest) return
    data.value = found
    error.value = ''
  } catch (e) {
    if (request === latest) error.value = errorMessage(e, 'Impossible de charger les épisodes à voir.')
  } finally {
    if (request === latest) busy.value = false
  }
}

watch(() => [props.person, props.status], () => {
  data.value = null
  void load(1)
})
watch(() => props.version, () => { void load(data.value?.page ?? 1) })
void load(1)
</script>

<style scoped>
.episodes { margin-top: 24px; }
h3 { margin: 0 0 8px; }
.note { margin: 0 0 10px; font-size: 14px; }
.scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th { text-align: left; font-size: 14px; color: var(--text-muted); }
th, td { padding: 9px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
.date { white-space: nowrap; }
.pager { display: flex; align-items: center; justify-content: center; gap: 14px; margin-top: 14px; }
@media (max-width: 560px) { th, td { padding: 8px 6px; font-size: 14px; } }
</style>
