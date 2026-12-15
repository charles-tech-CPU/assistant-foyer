<template>
  <div class="page-head">
    <h2>Quiz Pokémon</h2>
    <PersonPicker />
  </div>
  <p v-if="error" class="error">{{ error }}</p>

  <p v-if="pokedex && !pokedex.count" class="card muted">
    Le Pokédex n'est pas encore importé. Sur le serveur :
    <code>docker exec assistant-foyer-backend python -m app.pokemon.importer</code> (quelques minutes, une seule fois).
  </p>

  <template v-else-if="pokedex && personId">
    <QuizRound
      v-if="round"
      :round="round"
      :busy="busy"
      @answer="answer"
      @hint="hint"
      @finish="finish"
      @expired="refresh"
      @again="play(round.mode)"
      @menu="backToMenu"
    />

    <template v-else>
      <div class="card options">
        <label>
          Génération
          <select v-model="generation">
            <option :value="null">Toutes</option>
            <option v-for="g in pokedex.generations" :key="g" :value="g">{{ g }}</option>
          </select>
        </label>
        <label>
          Type (« Cite un type »)
          <select v-model="type">
            <option :value="null">Au hasard</option>
            <option v-for="t in pokedex.types" :key="t.value" :value="t.value">{{ t.label }}</option>
          </select>
        </label>
        <span class="muted small">{{ pokedex.count }} Pokémon dans le Pokédex local.</span>
      </div>

      <div class="modes">
        <button v-for="m in modes" :key="m.key" type="button" class="mode card" :disabled="busy" @click="play(m.key)">
          <strong>{{ m.label }}</strong>
          <span class="muted">{{ m.description }}</span>
          <span class="mode-score">{{ scoreText(m.key) }}</span>
        </button>
      </div>
    </template>
  </template>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import QuizRound from '../components/QuizRound.vue'
import { loadPersons, personId } from '../media'
import api, { errorMessage } from '../services/api'

const pokedex = ref(null)
const modes = ref([])
const scores = ref({})
const round = ref(null)
const generation = ref(null)
const type = ref(null)
const busy = ref(false)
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

async function loadScores() {
  if (!personId.value) return
  const rows = await call(() => api.getPokemonScores(personId.value), 'Impossible de lire les scores.')
  if (rows) scores.value = Object.fromEntries(rows.map(r => [r.mode, r]))
}

async function play(mode) {
  const started = await call(
    () => api.startPokemonRound(personId.value, mode, generation.value, type.value),
    'Impossible de lancer cette partie.'
  )
  if (started) round.value = started
}

async function update(action, fallback) {
  const next = await call(action, fallback)
  if (!next) return
  round.value = next
  if (next.finished) void loadScores()
}

const answer = value => update(() => api.answerPokemon(round.value.id, String(value)), 'Réponse non enregistrée.')
const hint = kind => update(() => api.pokemonHint(round.value.id, kind), 'Indice indisponible.')
const finish = () => update(() => api.finishPokemonRound(round.value.id), 'Impossible de terminer la partie.')
const refresh = () => update(() => api.getPokemonRound(round.value.id), 'Impossible de relire la partie.')

function backToMenu() {
  round.value = null
}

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
code {
  background: var(--surface-2);
  padding: 2px 6px;
  border-radius: 6px;
}
</style>
