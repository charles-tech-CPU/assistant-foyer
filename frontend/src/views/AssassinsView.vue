<template>
  <div class="page-head">
    <h2>Assassin's Creed</h2>
  </div>
  <div class="tabs" role="tablist" aria-label="Parties de la page">
    <button
      v-for="t in TABS"
      :key="t.key"
      type="button"
      role="tab"
      :class="{ active: tab === t.key }"
      :aria-selected="tab === t.key"
      @click="tab = t.key"
    >{{ t.label }}</button>
  </div>
  <p v-if="error" class="error">{{ error }}</p>
  <p v-if="!data && !error" class="muted">Chargement…</p>

  <!-- Fresque chronologique : la fresque personnelle, deposee sur le serveur (jamais dans le depot) -->
  <section v-if="tab === 'fresque'" class="card fresque">
    <p v-if="fresque.loading" class="muted">Chargement de la fresque…</p>
    <p v-else-if="fresque.missing" class="muted">
      La fresque n'est pas encore déposée sur le serveur (voir le README, section Assassin's Creed).
    </p>
    <p v-else-if="fresque.error" class="error">{{ fresque.error }}</p>
    <AcFresque v-else-if="fresque.doc" :doc="fresque.doc" />
  </section>

  <div v-else-if="data" class="layout">
    <!-- Epoques dans l'ordre du recit -->
    <ol class="eras" aria-label="Époques, dans l'ordre du récit">
      <li v-for="e in data.eras" :key="e.id">
        <button
          type="button"
          class="era"
          :class="{ active: e.id === eraId }"
          :aria-pressed="e.id === eraId"
          @click="selectEra(e.id)"
        >
          <strong>{{ e.title }}</strong>
          <span class="muted">{{ e.period }}</span>
          <span v-if="e.total" class="progress">{{ e.done }} / {{ e.total }}</span>
        </button>
      </li>
    </ol>

    <section v-if="era" class="card era-detail" :aria-label="era.title">
      <div class="era-head">
        <h3>{{ era.title }}</h3>
        <span class="muted">{{ era.period }}</span>
      </div>
      <div class="games" role="tablist" aria-label="Jeux et DLC">
        <button
          v-for="g in era.games"
          :key="g.id"
          type="button"
          role="tab"
          class="game"
          :class="{ active: g.id === gameId }"
          :aria-selected="g.id === gameId"
          @click="selectGame(g.id)"
        >
          {{ g.title }}
          <span v-if="g.kind === 'dlc'" class="dlc">DLC</span>
          <span v-if="g.total" class="muted small">{{ g.done }} / {{ g.total }}</span>
        </button>
      </div>

      <template v-if="game">
        <AcMap :map="game.map" :selected="zone" @select="zone = $event" />

        <h4>Checklist</h4>
        <p v-if="!game.checklist.length" class="muted">
          Checklist à venir : missions, séquences et collectibles de {{ game.title }}.
        </p>
        <section v-for="s in sections" :key="s.id" class="section">
          <h5>{{ s.title }} <span class="muted small">{{ s.items.filter(i => i.done).length }} / {{ s.items.length }}</span></h5>
          <ul class="items">
            <li v-for="item in s.items" :key="item.id">
              <label>
                <input
                  type="checkbox"
                  :checked="item.done"
                  :disabled="busy"
                  @change="toggle(item, $event.target.checked)"
                />
                <span :class="{ done: item.done }">{{ item.label }}</span>
              </label>
            </li>
          </ul>
        </section>
        <p v-if="zone && game.checklist.length && !sections.length" class="muted">Rien dans cette zone.</p>
      </template>
    </section>
  </div>
</template>

<script setup>
// Assassin's Creed : epoques du recit (fresque personnelle), jeux et DLC de chacune, avec carte et checklist.
// La progression est commune au foyer : cocher ici coche pour tout le monde.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import AcFresque from '../components/AcFresque.vue'
import AcMap from '../components/AcMap.vue'
import api, { errorMessage } from '../services/api'

const TABS = [
  { key: 'epoques', label: '🗡️ Époques' },
  { key: 'fresque', label: '🧬 Fresque chronologique' }
]
const tab = ref('epoques')
const data = ref(null)
const error = ref('')
const busy = ref(false)
const eraId = ref(null)
const gameId = ref(null)
const zone = ref(null)
const fresque = reactive({ doc: null, loading: false, missing: false, error: '' })

// La fresque (plusieurs centaines de Ko) n'est chargee qu'a l'ouverture de son onglet
watch(tab, async t => {
  if (t !== 'fresque' || fresque.doc || fresque.loading) return
  fresque.loading = true
  fresque.error = ''
  try {
    fresque.doc = await api.getAssassinsFresque()
    fresque.missing = false
  } catch (e) {
    if (e?.response?.status === 404) fresque.missing = true
    else fresque.error = errorMessage(e, 'Impossible de charger la fresque.')
  } finally {
    fresque.loading = false
  }
})

const era = computed(() => data.value?.eras.find(e => e.id === eraId.value) ?? null)
const game = computed(() => era.value?.games.find(g => g.id === gameId.value) ?? null)
// Sections de la checklist, limitees a la zone choisie sur la carte
const sections = computed(() => {
  if (!game.value) return []
  if (!zone.value) return game.value.checklist
  return game.value.checklist
    .map(s => ({ ...s, items: s.items.filter(i => i.zone === zone.value) }))
    .filter(s => s.items.length)
})

function selectEra(id) {
  eraId.value = id
  selectGame(era.value.games[0]?.id ?? null)
}
function selectGame(id) {
  gameId.value = id
  zone.value = null
}

async function toggle(item, done) {
  busy.value = true
  error.value = ''
  try {
    data.value = await api.setAssassinsProgress(`${game.value.id}/${item.id}`, done)
  } catch (e) {
    error.value = errorMessage(e, 'Impossible d\'enregistrer la case.')
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  try {
    data.value = await api.getAssassins()
    selectEra(data.value.eras[0]?.id ?? null)
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger la fresque Assassin\'s Creed.')
  }
})
</script>

<style scoped>
.tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
.tabs button { background: #fff; color: var(--text); border: 2px solid var(--border); }
.tabs button.active { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, white); }
.layout { display: grid; grid-template-columns: minmax(220px, 280px) 1fr; gap: 16px; align-items: start; }
@media (max-width: 760px) {
  .layout { grid-template-columns: 1fr; }
  .eras { flex-direction: row; overflow-x: auto; padding-bottom: 6px; }
  .eras li { flex: 0 0 170px; }
}
.eras { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.era {
  width: 100%; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; text-align: left;
  background: var(--surface); color: var(--text); border: 2px solid var(--border); border-left: 6px solid #b91c1c;
  font-weight: 400;
}
.era.active { border-color: #b91c1c; background: #fdecec; }
.era .muted { font-size: 13px; }
.progress { font-size: 13px; font-weight: 700; color: #b91c1c; }
.era-detail { display: flex; flex-direction: column; gap: 14px; }
.era-head { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.era-head h3 { margin: 0; }
.games { display: flex; flex-wrap: wrap; gap: 8px; }
.game { background: var(--surface-2); color: var(--text); border: 2px solid var(--border); display: flex; gap: 6px; align-items: center; }
.game.active { border-color: #b91c1c; background: #fdecec; }
.dlc { font-size: 11px; font-weight: 800; padding: 2px 6px; border-radius: 6px; background: #1f2937; color: #fff; }
h4 { margin: 4px 0 0; }
h5 { margin: 0 0 6px; font-size: 15px; }
.items { list-style: none; padding: 0; margin: 0 0 8px; display: flex; flex-direction: column; gap: 4px; }
.items label { display: flex; gap: 10px; align-items: center; min-height: 40px; cursor: pointer; }
.items input { width: 22px; height: 22px; }
.done { text-decoration: line-through; color: var(--text-muted); }
.small { font-size: 13px; }
.fresque h3 { margin-top: 0; }
</style>
