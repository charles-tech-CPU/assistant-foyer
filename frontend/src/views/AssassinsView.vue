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

        <div class="check-head">
          <h4>Checklist</h4>
          <!-- Jeu a deux personnages (Shadows) : ce qui ne concerne que l'un d'eux est marque, et filtrable -->
          <div v-if="game.characters?.length" class="who-filter" role="group" aria-label="Personnage">
            <button type="button" :class="{ active: !who }" :aria-pressed="!who" @click="who = null">Tous</button>
            <button
              v-for="c in game.characters"
              :key="c.id"
              type="button"
              :class="['who-' + c.id, { active: who === c.id }]"
              :aria-pressed="who === c.id"
              @click="who = c.id"
            >{{ c.name }} seulement</button>
          </div>
        </div>
        <p v-if="!game.checklist.length" class="muted">
          Checklist à venir : missions, séquences et collectibles de {{ game.title }}.
        </p>
        <section v-for="s in sections" :key="s.id" class="section">
          <h5>
            {{ s.title }}
            <span v-if="s.who" :class="['who', 'who-' + s.who]">{{ characterName(s.who) }}</span>
            <span v-if="s.kind !== 'counters'" class="muted small">{{ s.items.filter(i => i.done).length }} / {{ s.items.length }}</span>
          </h5>
          <p v-if="s.note" class="muted small note">{{ s.note }}</p>

          <!-- Compteurs par province : la province se choisit sur la carte -->
          <template v-if="s.kind === 'counters'">
            <p v-if="!zone" class="muted small">Touche une province sur la carte pour compter. Totaux de toutes les provinces :</p>
            <ul class="counters">
              <li v-for="c in s.counters" :key="c.id">
                <span class="c-label">
                  {{ c.label }}
                  <span v-if="c.who" :class="['who', 'who-' + c.who]">{{ characterName(c.who) }}</span>
                  <span v-if="c.note" class="muted small">· {{ c.note }}</span>
                </span>
                <span v-if="zone" class="c-edit">
                  <button type="button" class="secondary step" :disabled="busy || !c.zones[zone].count" :aria-label="`${c.label} : un de moins`" @click="count(s, c, c.zones[zone].count - 1)">−</button>
                  <strong>{{ c.zones[zone].count }}</strong>
                  <button type="button" class="secondary step" :disabled="busy" :aria-label="`${c.label} : un de plus`" @click="count(s, c, c.zones[zone].count + 1)">+</button>
                  <span class="muted">/</span>
                  <input
                    class="total"
                    type="number"
                    min="0"
                    :value="c.zones[zone].total ?? ''"
                    placeholder="?"
                    :aria-label="`${c.label} : total dans la province`"
                    :disabled="busy"
                    @change="setTotal(s, c, $event.target.value)"
                  />
                </span>
                <span v-else class="c-total">{{ c.count }} / {{ c.total ?? '?' }}</span>
              </li>
            </ul>
          </template>

          <ul v-else class="items">
            <li v-for="item in s.items" :key="item.id">
              <label>
                <input
                  type="checkbox"
                  :checked="item.done"
                  :disabled="busy"
                  @change="toggle(item, $event.target.checked)"
                />
                <span :class="{ done: item.done }">
                  {{ item.label }}
                  <span v-if="item.who && !s.who" :class="['who', 'who-' + item.who]">{{ characterName(item.who) }}</span>
                  <span v-if="item.note" class="muted small">· {{ item.note }}</span>
                </span>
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
const who = ref(null) // personnage choisi (Shadows : Naoe ou Yasuke), null = tous
const characterName = id => game.value?.characters?.find(c => c.id === id)?.name ?? id
// Concerne le personnage choisi : commun aux deux, ou propre a lui
const forWho = x => !who.value || !x.who || x.who === who.value

// Sections de la checklist, limitees a la zone choisie sur la carte et au personnage choisi
const sections = computed(() => {
  if (!game.value) return []
  return game.value.checklist
    .filter(forWho)
    .map(s => s.kind === 'counters'
      ? { ...s, counters: s.counters.filter(forWho) }
      : { ...s, items: s.items.filter(i => forWho(i) && (!zone.value || i.zone === zone.value)) })
    .filter(s => (s.kind === 'counters' ? s.counters.length : s.items.length))
})

function selectEra(id) {
  eraId.value = id
  selectGame(era.value.games[0]?.id ?? null)
}
function selectGame(id) {
  gameId.value = id
  zone.value = null
  who.value = null
}

async function saveCounter(section, counter, body) {
  busy.value = true
  error.value = ''
  try {
    data.value = await api.setAssassinsCounter({ key: `${game.value.id}/${section.id}/${counter.id}/${zone.value}`, ...body })
  } catch (e) {
    error.value = errorMessage(e, 'Impossible d\'enregistrer le compteur.')
  } finally {
    busy.value = false
  }
}
const count = (s, c, n) => saveCounter(s, c, { count: Math.max(0, n) })
function setTotal(s, c, raw) {
  const n = Number.parseInt(raw, 10)
  return saveCounter(s, c, Number.isNaN(n) ? { clear_total: true } : { total: Math.max(0, n) })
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
.check-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.who-filter { display: flex; gap: 6px; flex-wrap: wrap; }
.who-filter button { background: var(--surface); color: var(--text); border: 2px solid var(--border); padding: 6px 12px; }
.who-filter button.active { border-color: #b91c1c; background: #fdecec; }
/* Ce qui ne concerne qu'un personnage : pastille a sa couleur */
.who { display: inline-block; font-size: 11px; font-weight: 800; padding: 1px 7px; border-radius: 999px; margin-left: 6px; vertical-align: middle; color: #fff; }
.who-naoe.who, .who-filter .who-naoe.active { background: #7c3aed; color: #fff; border-color: #7c3aed; }
.who-yasuke.who, .who-filter .who-yasuke.active { background: #b45309; color: #fff; border-color: #b45309; }
.note { margin: -2px 0 8px; }
.counters { list-style: none; padding: 0; margin: 0 0 8px; display: flex; flex-direction: column; gap: 4px; }
.counters li { display: flex; justify-content: space-between; align-items: center; gap: 10px; min-height: 40px; border-bottom: 1px solid var(--border); flex-wrap: wrap; }
.c-edit { display: flex; align-items: center; gap: 6px; }
.step { width: 36px; height: 36px; padding: 0; font-size: 18px; }
.total { width: 64px; }
.c-total { font-weight: 700; white-space: nowrap; }
</style>
