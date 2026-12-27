<template>
  <div class="page-head">
    <h2>Pokémon</h2>
    <PersonPicker v-if="tab === 'quiz'" />
  </div>
  <div class="tabs" role="tablist" aria-label="Parties de la section">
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
  <p v-if="error && tab === 'quiz'" class="error">{{ error }}</p>

  <p v-if="pokedex && !pokedex.count" class="card muted">
    Le Pokédex n'est pas encore importé. Sur le serveur :
    <code>docker exec assistant-foyer-backend python -m app.pokemon.importer</code> (quelques minutes, une seule fois).
  </p>

  <PokedexTable v-else-if="tab === 'pokedex'" />

  <template v-else-if="pokedex && personId">
    <QuizRound
      v-if="round"
      :round="round"
      :busy="busy"
      @answer="answer"
      @hint="hint"
      @finish="finish"
      @expired="refresh"
      @again="play(round.mode, lastOptions)"
      @menu="backToMenu"
    />

    <!-- Avant certains modes : choisir la generation (ou le type) a jouer -->
    <section v-else-if="setup" class="card setup">
      <div class="setup-head">
        <h3>{{ setup.label }} : {{ setup.ask === 'generation' ? 'quelle génération ?' : 'quel type ?' }}</h3>
        <button type="button" class="secondary" @click="setup = null">← Modes</button>
      </div>
      <div class="picks">
        <template v-if="setup.ask === 'generation'">
          <label v-for="g in pokedex.generations" :key="g" class="gen-pick" :class="{ on: picked.includes(g) }">
            <input v-model="picked" type="checkbox" :value="g" />
            Génération {{ g }}
          </label>
        </template>
        <template v-else>
          <button
            v-for="t in pokedex.types"
            :key="t.value"
            type="button"
            :disabled="busy"
            @click="play(setup.key, { type: t.value })"
          >{{ t.label }}</button>
        </template>
      </div>
      <div v-if="setup.ask === 'generation'" class="gen-actions">
        <button type="button" class="secondary" @click="toggleAll">
          {{ picked.length === pokedex.generations.length ? 'Tout décocher' : 'Tout cocher' }}
        </button>
        <button type="button" :disabled="busy || !picked.length" @click="play(setup.key, { generations: [...picked].sort((a, b) => a - b) })">
          Valider ({{ picked.length }} génération{{ picked.length > 1 ? 's' : '' }})
        </button>
      </div>
    </section>

    <template v-else>
      <div class="card options">
        <label>
          Génération
          <select v-model="generation">
            <option :value="null">Toutes</option>
            <option v-for="g in pokedex.generations" :key="g" :value="g">{{ g }}</option>
          </select>
        </label>
        <span class="muted small">{{ pokedex.count }} Pokémon dans le Pokédex local.</span>
      </div>

      <div class="modes">
        <button v-for="m in modes" :key="m.key" type="button" class="mode card" :disabled="busy" @click="choose(m)">
          <strong>{{ m.label }}</strong>
          <span class="muted">{{ m.description }}</span>
          <span class="mode-score">{{ scoreText(m.key) }}</span>
        </button>
      </div>

      <section class="card board" aria-label="Classement">
        <div class="board-head">
          <h3>🏆 Classement</h3>
          <label class="sr-only" for="board-mode">Mode du classement</label>
          <select id="board-mode" v-model="boardMode">
            <option :value="null">Tous les modes</option>
            <option v-for="m in modes" :key="m.key" :value="m.key">{{ m.label }}</option>
          </select>
        </div>
        <p v-if="!board.length" class="muted">Personne n'a encore marqué de points ici.</p>
        <ol v-else class="ranking">
          <li v-for="row in board" :key="row.person" :class="{ me: row.person === personId }">
            <span class="rank">{{ MEDALS[row.rank] ?? `${row.rank}.` }}</span>
            <strong class="who">{{ personName(row.person) }}</strong>
            <span class="pts">{{ row.points }} pt{{ row.points > 1 ? 's' : '' }}</span>
            <span class="muted small">{{ row.played }} partie{{ row.played > 1 ? 's' : '' }} · record {{ row.best }}</span>
          </li>
        </ol>
      </section>
    </template>
  </template>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import PokedexTable from '../components/PokedexTable.vue'
import QuizRound from '../components/QuizRound.vue'
import { loadPersons, personId, persons } from '../media'
import api, { errorMessage } from '../services/api'

const TABS = [
  { key: 'quiz', label: '🎮 Quiz' },
  { key: 'pokedex', label: '📖 Pokédex' }
]
const tab = ref('quiz')
const pokedex = ref(null)
const modes = ref([])
const scores = ref({})
const round = ref(null)
const generation = ref(null)
const busy = ref(false)
// Classement par points, toutes personnes du foyer confondues (un mode, ou tous)
const board = ref([])
const boardMode = ref(null)
const MEDALS = { 1: '🥇', 2: '🥈', 3: '🥉' }
const personName = id => persons.value.find(p => p.id === id)?.firstName ?? `Personne ${id}`
const error = ref('')

function scoreText(mode) {
  const s = scores.value[mode]
  if (!s?.played) return 'Pas encore joué'
  return `${s.points} pt${s.points > 1 ? 's' : ''} · ${s.played} partie${s.played > 1 ? 's' : ''} · record ${s.best}`
}

async function call(action, fallback) {
  busy.value = true
  error.value = ''
  try {
    return await action()
  } catch (e) {
    error.value = errorMessage(e, fallback)
    return null
  } finally {
    busy.value = false
  }
}

async function loadBoard() {
  try {
    board.value = await api.getPokemonLeaderboard(boardMode.value)
  } catch {
    board.value = []
  }
}

async function loadScores() {
  void loadBoard()
  if (!personId.value) return
  const rows = await call(() => api.getPokemonScores(personId.value), 'Impossible de lire les scores.')
  if (rows) scores.value = Object.fromEntries(rows.map(r => [r.mode, r]))
}

// Modes qui demandent un choix avant de commencer (la generation, ou le type), au lieu des menus generaux.
const SETUP = { generation: 'generation', citer: 'type' }
const setup = ref(null)
const lastOptions = ref({})
const picked = ref([]) // generations cochees (une, plusieurs ou toutes)

function toggleAll() {
  picked.value = picked.value.length === pokedex.value.generations.length ? [] : [...pokedex.value.generations]
}

function choose(m) {
  if (SETUP[m.key]) setup.value = { key: m.key, label: m.label, ask: SETUP[m.key] }
  else void play(m.key)
}

async function play(mode, options = null) {
  const chosen = options ?? { generation: generation.value }
  const started = await call(
    () => api.startPokemonRound(personId.value, mode, chosen.generation ?? null, chosen.type ?? null, chosen.generations ?? null),
    'Impossible de lancer cette partie.'
  )
  if (!started) return
  lastOptions.value = chosen
  setup.value = null
  round.value = started
}

async function update(action, fallback) {
  const next = await call(action, fallback)
  if (!next) return
  round.value = next
  if (next.finished) void loadScores()
}

const answer = (value, cell = null) =>
  update(() => api.answerPokemon(round.value.id, String(value), cell), 'Réponse non enregistrée.')
const hint = kind => update(() => api.pokemonHint(round.value.id, kind), 'Indice indisponible.')
const finish = () => update(() => api.finishPokemonRound(round.value.id), 'Impossible de terminer la partie.')
const refresh = () => update(() => api.getPokemonRound(round.value.id), 'Impossible de relire la partie.')

function backToMenu() {
  round.value = null
  setup.value = null
  void loadScores()
}

watch(boardMode, loadBoard)

// Changer de personne en cours de partie : retour au menu (chacun ses parties et ses scores).
watch(personId, () => {
  round.value = null
  void loadScores()
})

onMounted(async () => {
  const loaded = await call(async () => {
    const [status, list] = await Promise.all([api.getPokedexStatus(), api.getPokemonModes(), loadPersons()])
    return { status, list }
  }, 'Impossible de charger le quiz (assistant ou calendrier injoignable).')
  if (!loaded) return
  pokedex.value = loaded.status
  modes.value = loaded.list
  await loadScores()
})
</script>

<style scoped>
.tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
.tabs button { background: #fff; color: var(--text); border: 2px solid var(--border); }
.tabs button.active { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, white); }
.setup-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.setup-head h3 { margin: 0; }
.gen-pick { display: inline-flex; align-items: center; gap: 6px; padding: 8px 12px; border: 1px solid var(--border, #ddd); border-radius: 999px; cursor: pointer; user-select: none; }
.gen-pick.on { border-color: var(--accent, #6366f1); background: color-mix(in srgb, var(--accent, #6366f1) 12%, transparent); font-weight: 600; }
.gen-actions { display: flex; gap: 10px; justify-content: flex-end; margin-top: 14px; flex-wrap: wrap; }
.picks { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 10px; margin-top: 14px; }
.options {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: flex-end;
  margin-bottom: 16px;
}
.options label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-weight: 600;
}
.modes {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 14px;
}
.mode {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  text-align: left;
  color: var(--text);
  font-weight: 400;
  min-height: 140px;
}
.mode strong {
  font-size: 18px;
}
.mode:hover {
  border-color: var(--primary);
}
.mode-score {
  margin-top: auto;
  font-size: 14px;
  font-weight: 600;
  color: var(--primary);
}
.small {
  font-size: 14px;
}
.board { margin-top: 18px; }
.board-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.board-head h3 { margin: 0; }
.ranking { list-style: none; padding: 0; margin: 12px 0 0; display: flex; flex-direction: column; gap: 8px; }
.ranking li {
  display: grid;
  grid-template-columns: 44px 1fr auto;
  grid-template-areas: "rank who pts" "rank detail detail";
  align-items: center;
  gap: 2px 10px;
  padding: 10px 14px;
  border-radius: 12px;
  background: var(--surface-2);
}
.ranking li.me { outline: 2px solid var(--primary); }
.rank { grid-area: rank; font-size: 24px; text-align: center; }
.who { grid-area: who; }
.pts { grid-area: pts; font-weight: 800; color: var(--primary); }
.ranking .small { grid-area: detail; }
code {
  background: var(--surface-2);
  padding: 2px 6px;
  border-radius: 6px;
}
</style>
