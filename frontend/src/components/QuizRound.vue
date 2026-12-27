<template>
  <section class="card round" aria-live="polite">
    <div class="head">
      <div>
        <p class="muted mode">{{ round.label }}</p>
        <h3>{{ round.question.prompt }}</h3>
      </div>
      <div class="actions">
        <span v-if="remaining !== null && !round.finished" class="timer" :class="{ low: remaining <= 10 }">{{ remaining }} s</span>
        <!-- Retour au choix des modes a tout moment : la partie en cours est simplement laissee de cote -->
        <button type="button" class="secondary" :disabled="busy" @click="emit('menu')">← Modes</button>
        <button v-if="!round.finished" type="button" class="secondary" :disabled="busy" @click="emit('finish')">
          {{ round.kind === 'list' || round.kind === 'grid' ? "J'ai fini" : 'Abandonner' }}
        </button>
      </div>
    </div>

    <!-- Ce qu'il faut reconnaitre -->
    <div v-if="mainImage" class="picture" :class="{ silhouette: isSilhouette }">
      <img :src="mainImage" :alt="isSilhouette ? 'Silhouette du Pokémon' : 'Pokémon'" />
    </div>
    <p v-if="round.question.types" class="types">{{ round.question.types.join(' / ') }}</p>
    <p v-if="round.question.number" class="dex">N° {{ round.question.number }}</p>

    <template v-if="round.kind === 'grid'">
      <QuizGrid :round="round" :selected="cell" :busy="busy" @select="selectCell" />
      <p v-if="!round.finished" class="muted small">
        Choisis une case, puis tape un nom. Plus les réponses sont rares, plus la case vaut de points ; une erreur lui
        enlève 1 point (au moins 1 reste).
      </p>
    </template>

    <!-- Devine les stats : une statistique par Pokemon, chacune une seule fois ; le verdict a la fin -->
    <div v-if="round.kind === 'draft'" class="draft">
      <div v-if="!round.finished" class="stat-picks">
        <button
          v-for="c in round.question.choices"
          :key="c.key"
          type="button"
          class="secondary"
          :disabled="busy || c.used"
          @click="emit('answer', c.key)"
        >
          {{ c.name }}<span v-if="c.used" class="sr-only"> (déjà attribuée)</span>
        </button>
      </div>
      <table v-if="round.turns.length" class="turns">
        <thead>
          <tr>
            <th scope="col">Pokémon</th>
            <th scope="col">Ton choix</th>
            <th v-if="round.finished" scope="col">Sa plus haute</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="t in round.turns" :key="t.id" :class="round.finished ? (t.ok ? 'ok' : 'ko') : ''">
            <th scope="row" class="who">
              <img v-if="t.imageUrl" :src="t.imageUrl" alt="" />
              {{ t.name }}
            </th>
            <td>
              {{ t.statLabel }}<template v-if="round.finished"> ({{ t.value }}) {{ t.ok ? '✅' : '❌' }}</template>
            </td>
            <td v-if="round.finished">{{ t.best.map(b => `${b.label} (${b.value})`).join(', ') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Choix (duel, intrus) -->
    <div v-else-if="round.kind === 'choice'" class="choices">
      <button
        v-for="c in round.question.choices"
        :key="c.key"
        type="button"
        class="choice"
        :class="choiceClass(c)"
        :disabled="busy || round.finished"
        @click="emit('answer', c.key)"
      >
        <img v-if="c.imageUrl" :src="c.imageUrl" :alt="c.name" />
        <strong>{{ c.name }}</strong>
        <span v-if="c.types.length" class="muted small">{{ c.types.join(' / ') }}</span>
        <span v-if="round.values" class="value-tag">{{ round.values[c.key] }}</span>
      </button>
    </div>

    <!-- Reponse libre -->
    <!-- Liste : la saisie reste visible en haut de l'ecran pendant qu'on fait defiler la grille -->
    <form v-else-if="!round.finished" class="form-row" :class="{ 'sticky-answer': round.kind === 'list' }" @submit.prevent="send">
      <label class="sr-only" for="quiz-answer">Ta réponse</label>
      <input
        id="quiz-answer"
        ref="input"
        v-model="text"
        :type="round.kind === 'number' ? 'number' : 'text'"
        :inputmode="round.kind === 'number' ? 'numeric' : 'text'"
        :placeholder="round.kind === 'number' ? 'Numéro…' : 'Nom du Pokémon…'"
        autocomplete="off"
        maxlength="100"
      />
      <button type="submit" :disabled="busy || !text.trim()">Valider</button>
      <p
        v-if="round.kind === 'list' && round.feedback"
        class="feedback in-bar"
        :class="{ ok: round.feedback.ok, ko: round.feedback.ok === false }"
      >
        {{ round.feedback.message }}
        <span class="muted">· {{ round.found.length }} / {{ round.question.count }}</span>
      </p>
    </form>

    <!-- Tous trouves : message bien visible -->
    <p v-if="round.complete" class="complete" role="status">{{ round.feedback?.message ?? 'Tu les as tous trouvés, bravo !' }}</p>
    <p v-else-if="round.feedback && !(round.kind === 'list' && !round.finished)" class="feedback" :class="{ ok: round.feedback.ok, ko: round.feedback.ok === false }">
      {{ round.feedback.message }}
    </p>
    <p v-if="round.maxWrong && !round.finished" class="muted small">
      Erreurs : {{ round.wrong }} / {{ round.maxWrong }}
    </p>

    <!-- Indices -->
    <div v-if="!round.finished && round.availableHints.length" class="hints">
      <span class="muted small">Indices (−{{ round.hintCost }} pt chacun) :</span>
      <button
        v-for="h in round.availableHints"
        :key="h.kind"
        type="button"
        class="secondary hint-btn"
        :disabled="busy"
        @click="emit('hint', h.kind)"
      >
        {{ h.label }}
      </button>
    </div>
    <ul v-if="round.hints.length" class="taken">
      <li v-for="(h, i) in round.hints" :key="i">
        <strong>{{ h.label }} :</strong>
        <img v-if="isImageHint(h)" :src="h.value" alt="" class="hint-img" :class="{ silhouette: h.kind === 'silhouette' }" />
        <template v-else> {{ h.kind === 'number' ? `N° ${h.value}` : h.value }}</template>
      </li>
    </ul>

    <!-- Devine-le : chaque proposition comparee au Pokemon secret (fleche : le secret est plus grand / plus petit) -->
    <div v-if="round.kind === 'guess' && round.guesses?.length" class="guesses-wrap">
      <table class="guesses">
        <caption class="muted small">↑ / ↓ : le Pokémon secret est plus grand / plus petit (ou plus / moins évolué) que ta proposition. Types : comparés emplacement par emplacement.</caption>
        <thead>
          <tr>
            <th scope="col">Pokémon</th>
            <th scope="col">Type 1</th>
            <th scope="col">Type 2</th>
            <th scope="col">Stade</th>
            <th scope="col">Génération</th>
            <th scope="col">Taille</th>
            <th scope="col">Poids</th>
            <th scope="col">Total stats</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="g in [...round.guesses].reverse()" :key="g.id">
            <th scope="row" class="who">
              <img v-if="g.imageUrl" :src="g.imageUrl" alt="" />
              {{ g.name }}
            </th>
            <!-- Chaque emplacement compare au meme emplacement du secret ; Type 2 vide si la proposition n'en a pas -->
            <template v-if="'type1' in g.match">
              <td :class="g.match.type1">{{ g.type1 }}<span class="why">{{ MATCH.slot[g.match.type1] }}</span></td>
              <td :class="g.match.type2 ?? 'empty'">{{ g.type2 ?? '—' }}<span v-if="g.match.type2" class="why">{{ MATCH.slot[g.match.type2] }}</span></td>
              <td :class="g.match.stage">{{ g.stage }}<span class="why">{{ MATCH.stage[g.match.stage] }}</span></td>
            </template>
            <!-- Partie commencee avant : types melanges, pas de stade -->
            <template v-else>
              <td :class="g.match.types" colspan="2">{{ g.types.join(' / ') }}<span class="why">{{ MATCH.types[g.match.types] }}</span></td>
              <td class="empty">—</td>
            </template>
            <td v-for="col in COMPARED" :key="col" :class="g.match[col]">
              {{ g[col] }}<span class="why">{{ MATCH[col][g.match[col]] }}</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- Liste : trouves -->
    <div v-if="round.kind === 'list'" class="found">
      <p class="muted small">
        Trouvés : {{ round.found.length }} / {{ round.question.count }}
        <template v-if="round.wrong"> · erreurs : {{ round.wrong }}</template>
      </p>
      <p v-if="round.resumed && !round.finished" class="muted small">
        Progression sauvegardée à chaque Pokémon trouvé : reviens sur cette génération quand tu veux, tu reprendras ici.
      </p>
      <!-- "Tous les Pokemon" : partie gardee, progression par generation -->
      <template v-if="round.saved && !round.finished">
        <p class="muted small">Partie sauvegardée automatiquement : reviens quand tu veux, tu reprendras ici.</p>
        <ul class="gens">
          <li v-for="g in round.byGeneration" :key="g.generation">
            <span>Gén. {{ g.generation }}</span>
            <span class="bar" :style="{ '--done': `${(100 * g.found) / g.total}%` }" aria-hidden="true"></span>
            <span class="muted">{{ g.found }} / {{ g.total }}</span>
          </li>
        </ul>
      </template>
      <PokedexGrid
        v-if="round.question.dex"
        :dex="round.question.dex"
        :found-list="round.found"
        :solution="round.solution ?? []"
        :hints="round.finished ? {} : round.dexHints ?? {}"
      />
      <ul v-else class="chips">
        <li v-for="p in round.found" :key="p.id" class="chip">{{ p.name }}</li>
      </ul>
    </div>

    <!-- Fin de partie -->
    <div v-if="round.finished" class="end">
      <p class="score">
        {{ round.points }} point{{ round.points > 1 ? 's' : '' }}
        <span v-if="round.shared" class="muted">· type commun : {{ round.shared }}</span>
      </p>
      <!-- Grille du Pokedex : les oublies y sont deja devoiles -->
      <template v-if="missed.length && !round.question.dex">
        <p class="muted small">{{ round.kind === 'list' ? 'Il manquait :' : 'La réponse :' }}</p>
        <ul class="solution">
          <li v-for="p in missed" :key="p.id">
            <img v-if="p.imageUrl" :src="p.imageUrl" :alt="p.name" />
            <span>{{ p.name }} <span class="muted">N° {{ p.id }}</span></span>
          </li>
        </ul>
      </template>
      <div class="end-actions">
        <button type="button" @click="emit('again')">Rejouer</button>
        <button type="button" class="secondary" @click="emit('menu')">Changer de mode</button>
      </div>
    </div>
  </section>
</template>

<script setup>
// Une partie de quiz : question, reponse (texte, numero ou choix), indices, chrono et resultat.
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import PokedexGrid from './PokedexGrid.vue'
import QuizGrid from './QuizGrid.vue'

const props = defineProps({
  round: { type: Object, required: true },
  busy: { type: Boolean, default: false }
})
const emit = defineEmits(['answer', 'hint', 'finish', 'again', 'menu', 'expired'])

const text = ref('')
const input = ref(null)

// Grille : case visee (index ligne par ligne) ; une fois remplie, on passe a la prochaine case vide.
const cell = ref(null)
watch(
  () => props.round,
  round => {
    if (round.kind !== 'grid') return
    const free = i => !round.cells[i].pokemon
    if (cell.value !== null && free(cell.value)) return
    const next = round.cells.findIndex((_, i) => free(i))
    cell.value = next === -1 ? null : next
  },
  { immediate: true }
)
function selectCell(index) {
  cell.value = index
  input.value?.focus()
}

const revealed = computed(() => props.round.finished || props.round.hints.some(h => h.kind === 'image'))
const mainImage = computed(() => props.round.question.imageUrl ?? null)
const isSilhouette = computed(() => props.round.question.silhouette && !revealed.value)

const isImageHint = h => h.kind === 'image' || h.kind === 'silhouette'

// Reponses attendues pas trouvees (liste) ou la reponse (autres modes)
const missed = computed(() => {
  const found = new Set(props.round.found.map(p => p.id))
  const solution = props.round.solution ?? []
  return props.round.kind === 'list' ? solution.filter(p => !found.has(p.id)) : solution
})

// Fin d'un mode a choix : la ou les bonnes propositions (point fort : egalite possible) et celle choisie.
function choiceClass(c) {
  if (!props.round.finished || !props.round.right) return {}
  const right = props.round.right.includes(c.key)
  return { right, wrong: !right, picked: c.key === props.round.picked }
}

// Devine-le : colonnes comparees et ce que dit chaque comparaison sur le Pokemon secret.
const COMPARED = ['generation', 'height', 'weight', 'total']
const MATCH = {
  types: { exact: 'identiques', partial: 'un en commun', none: 'aucun en commun' },
  slot: { exact: 'même emplacement', partial: "à l'autre emplacement", none: 'absent' },
  stage: { higher: '↑ plus évolué', lower: '↓ moins évolué', equal: '= même stade' },
  generation: { higher: '↑ plus grande', lower: '↓ plus petite', equal: '= égale' },
  height: { higher: '↑ plus grand', lower: '↓ plus petit', equal: '= pareil' },
  weight: { higher: '↑ plus lourd', lower: '↓ plus léger', equal: '= pareil' },
  total: { higher: '↑ plus haut', lower: '↓ plus bas', equal: '= égal' }
}

async function send() {
  const value = text.value.trim()
  if (!value) return
  emit('answer', value, cell.value)
  text.value = ''
  await nextTick()
  input.value?.focus()
}

// Chrono (anciennes parties seulement, plus aucun mode n'en a) : decompte local ; a zero, l'ecran redemande la partie (le serveur la termine).
const remaining = ref(null)
let timer = null
function tick() {
  if (!props.round.deadline || props.round.finished) {
    remaining.value = null
    clearInterval(timer)
    return
  }
  const left = Math.ceil((new Date(props.round.deadline) - Date.now()) / 1000)
  remaining.value = Math.max(0, left)
  if (left <= 0) {
    clearInterval(timer)
    emit('expired')
  }
}
watch(
  () => [props.round.id, props.round.finished],
  () => {
    clearInterval(timer)
    tick()
    if (props.round.deadline && !props.round.finished) timer = setInterval(tick, 500)
    void nextTick(() => input.value?.focus())
  },
  { immediate: true }
)
onBeforeUnmount(() => clearInterval(timer))
</script>

<style scoped>
.round {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}
.head h3 {
  margin: 0;
}
.mode {
  margin: 0 0 2px;
  font-size: 14px;
  font-weight: 600;
}
.actions {
  display: flex;
  align-items: center;
  gap: 10px;
}
.timer {
  font-size: 22px;
  font-weight: 700;
  color: var(--primary);
  min-width: 56px;
  text-align: right;
}
.timer.low {
  color: var(--danger);
}
.picture {
  align-self: center;
  width: min(260px, 70vw);
  aspect-ratio: 1;
}
.picture img,
.choice img,
.solution img,
.hint-img {
  width: 100%;
  height: 100%;
  object-fit: contain;
  transition: filter 0.6s ease;
}
/* Silhouette : l'image en noir, revelee par l'indice "Image en couleur" ou a la fin */
.silhouette img,
img.silhouette {
  filter: brightness(0);
}
.dex {
  align-self: center;
  font-size: 40px;
  font-weight: 800;
  margin: 0;
}
.stat-picks {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 10px;
}
.stat-picks button:disabled {
  text-decoration: line-through;
  opacity: 0.45;
}
.turns {
  width: 100%;
  margin-top: 12px;
  border-collapse: separate;
  border-spacing: 0 4px;
  font-size: 14px;
}
.turns th,
.turns td {
  padding: 6px 8px;
  text-align: left;
}
.turns thead th {
  color: var(--text-muted);
  font-weight: 600;
}
.turns .who img {
  width: 36px;
  height: 36px;
  object-fit: contain;
  vertical-align: middle;
}
.turns tr.ok td,
.turns tr.ok th {
  background: #e3f5ea;
}
.turns tr.ko td,
.turns tr.ko th {
  background: #fde8e8;
}
.bar {
  display: block;
  height: 10px;
  border-radius: 999px;
  background: var(--primary);
}
.choices {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
}
.choice {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  padding: 12px;
  background: var(--surface-2);
  border: 2px solid var(--border);
  color: var(--text);
  min-height: 0;
}
.choice img {
  width: 120px;
  height: 120px;
}
.choice.right {
  border-color: var(--success);
  background: #e3f5ea;
}
.choice.wrong {
  opacity: 0.6;
}
.choice.picked {
  outline: 3px solid var(--primary);
  outline-offset: 2px;
  opacity: 1;
}
.types {
  align-self: center;
  margin: 0;
  font-weight: 600;
  color: var(--text-muted);
}
.guesses-wrap {
  overflow-x: auto;
}
.guesses {
  width: 100%;
  border-collapse: separate;
  border-spacing: 4px;
  font-size: 14px;
}
.guesses caption {
  text-align: left;
  margin-bottom: 4px;
}
.guesses th,
.guesses td {
  padding: 6px 8px;
  border-radius: 8px;
  text-align: center;
  white-space: nowrap;
}
.guesses thead th {
  font-weight: 600;
  color: var(--text-muted);
}
.guesses .who {
  text-align: left;
  font-weight: 600;
}
.guesses .who img {
  width: 36px;
  height: 36px;
  vertical-align: middle;
}
.guesses td {
  background: var(--surface-2);
  border: 1px solid var(--border);
  font-weight: 600;
}
.guesses td.exact,
.guesses td.equal {
  background: #e3f5ea;
  border-color: var(--success);
}
.guesses td.partial {
  background: var(--warning-bg);
  border-color: var(--warning-border);
}
.guesses td.none {
  background: #fde8e8;
  border-color: var(--danger);
}
/* Type 2 absent de la proposition : rien a comparer */
.guesses td.empty {
  color: var(--text-muted);
}
.guesses .why {
  display: block;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-muted);
}
.value-tag {
  font-weight: 700;
}
.feedback {
  margin: 0;
  font-weight: 600;
}
.sticky-answer {
  position: sticky;
  top: 0;
  z-index: 5;
  margin: 0 -18px;
  padding: 10px 18px;
  background: #fff;
  border-bottom: 1px solid var(--border);
  box-shadow: 0 6px 10px -8px rgba(0, 0, 0, 0.25);
}
.feedback.in-bar {
  flex: 1 1 100%;
}
.complete {
  margin: 0;
  padding: 14px 18px;
  border-radius: 12px;
  background: #e3f5ea;
  border: 2px solid var(--success);
  color: var(--success);
  font-size: 20px;
  font-weight: 800;
  text-align: center;
}
.feedback.ok {
  color: var(--success);
}
.feedback.ko {
  color: var(--danger);
}
.hints {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.hint-btn {
  min-height: 40px;
  padding: 6px 12px;
  font-size: 14px;
}
.taken {
  margin: 0;
  padding-left: 18px;
}
.taken li {
  margin: 4px 0;
}
.hint-img {
  width: 90px;
  height: 90px;
  vertical-align: middle;
}
.chips {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.chip {
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--primary-soft);
  color: var(--primary);
  font-weight: 600;
  font-size: 14px;
}
.score {
  font-size: 22px;
  font-weight: 700;
  margin: 0;
}
.solution {
  list-style: none;
  padding: 0;
  margin: 0;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(120px, 1fr));
  gap: 8px;
}
.solution li {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  font-size: 14px;
}
.solution img {
  width: 80px;
  height: 80px;
}
.end-actions {
  display: flex;
  gap: 10px;
  margin-top: 6px;
}
.small {
  font-size: 14px;
  margin: 0;
}
.gens { list-style: none; padding: 0; margin: 8px 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 6px 16px; }
.gens li { display: grid; grid-template-columns: 64px 1fr 70px; align-items: center; gap: 8px; font-size: 14px; }
.bar { height: 10px; border-radius: 999px; background: linear-gradient(90deg, var(--success) var(--done), var(--surface-2) var(--done)); }
</style>
