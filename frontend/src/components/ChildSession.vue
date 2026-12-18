<template>
  <p v-if="error" class="error">{{ error }}</p>

  <section v-if="seance" class="card session">
    <!-- Les blocs de la seance, toujours dans le meme ordre -->
    <ol class="blocks" aria-label="Étapes de la séance">
      <li v-for="(b, i) in blocks" :key="b.key" :class="{ done: i < blockIndex, now: i === blockIndex }">
        <span class="block-icon" aria-hidden="true">{{ i < blockIndex ? '⭐' : b.icon }}</span>
        <span class="block-label">{{ b.label }}</span>
        <span class="bar" aria-hidden="true"><span :style="{ width: `${progressOf(b)}%` }"></span></span>
      </li>
    </ol>

    <div v-if="finished" class="pause" aria-live="polite">
      <MascotFriend mood="happy">Séance terminée, bravo ! 🏆</MascotFriend>
      <p class="muted">Tu as fait {{ seance.exercises.length }} exercices. Repose-toi bien !</p>
      <button type="button" class="secondary" :disabled="busy" @click="again">Encore une séance</button>
    </div>

    <!-- Pause avant la seance et entre deux blocs (un clic est aussi necessaire pour que la voix puisse parler) -->
    <div v-else-if="waiting" class="pause" aria-live="polite">
      <MascotFriend :mood="justDone ? 'happy' : 'idle'">{{ pauseTitle }} {{ block.icon }}</MascotFriend>
      <p class="muted">{{ position ? 'Tu peux faire une pause : ta séance est gardée.' : `Environ ${seance.minutes} minutes, à ton rythme.` }}</p>
      <button type="button" @click="waiting = false">{{ position ? 'Continuer' : 'Commencer' }}</button>
    </div>

    <template v-else>
      <ol v-if="block.key === 'lecture'" class="steps" aria-label="Étapes de la lecture">
        <li v-for="s in READING_STEPS" :key="s.kind" :class="{ now: s.kind === current.kind }">{{ s.label }}</li>
      </ol>
      <ChildExercise
        :key="`${seance.id}-${position}`"
        :exercise="current"
        :place="{ sessionId: seance.id, position }"
        :last="position + 1 === seance.exercises.length"
        @answered="emit('answered')"
        @next="nextOne"
      />
    </template>
  </section>
</template>

<script setup>
// Seance du jour (environ 30 min) : lecture, ecriture, problemes, nombres. Le serveur garde ou elle en est :
// on peut fermer la page et reprendre plus tard dans la journee.
import { computed, onMounted, ref } from 'vue'
import ChildExercise from './ChildExercise.vue'
import MascotFriend from './MascotFriend.vue'
import api, { errorMessage } from '../services/api'

const emit = defineEmits(['answered'])

const READING_STEPS = [
  { kind: 'lettre', label: 'Lettres' },
  { kind: 'syllabe', label: 'Syllabes' },
  { kind: 'mot', label: 'Mots' },
  { kind: 'phrase', label: 'Phrases' }
]

const seance = ref(null)
const position = ref(0)
const waiting = ref(true)
const busy = ref(false)
const error = ref('')

// Chaque bloc avec la place de son premier exercice dans la seance (un bloc vide n'est pas montre).
const blocks = computed(() => {
  let start = 0
  return seance.value.blocks.map(b => {
    const placed = { ...b, start }
    start += b.count
    return placed
  }).filter(b => b.count)
})
const finished = computed(() => position.value >= seance.value.exercises.length)
const current = computed(() => seance.value.exercises[position.value])
const blockIndex = computed(() => (finished.value ? blocks.value.length : blocks.value.findIndex(b => b.key === current.value.block)))
const block = computed(() => blocks.value[blockIndex.value])
const progressOf = b => Math.min(Math.max((100 * (position.value - b.start)) / b.count, 0), 100)
const justDone = computed(() => position.value > 0 && position.value === block.value.start)
const pauseTitle = computed(() => {
  if (!position.value) return 'Ta séance du jour est prête !'
  return justDone.value ? `Bravo ! On passe à : ${block.value.label}` : 'On reprend où tu en étais ?'
})

function show(loaded) {
  seance.value = loaded
  position.value = loaded.position
  waiting.value = true
}

function nextOne() {
  position.value += 1
  if (!finished.value && position.value === block.value.start) waiting.value = true
}

async function load(call) {
  busy.value = true
  error.value = ''
  try {
    show(await call())
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de préparer la séance.')
  } finally {
    busy.value = false
  }
}

const again = () => load(api.newChildSession)
onMounted(() => load(api.getChildSession))
</script>

<style scoped>
.session { display: flex; flex-direction: column; align-items: center; gap: 20px; padding: 20px 18px 28px; }
.blocks { list-style: none; margin: 0; padding: 0; width: 100%; display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
.blocks li { display: flex; flex-direction: column; align-items: center; gap: 4px; color: var(--text-muted); font-weight: 600; }
.blocks li.now { color: var(--text); }
.block-icon { font-size: 26px; }
.blocks li:not(.now, .done) .block-icon { opacity: 0.45; }
.bar { width: 100%; height: 10px; border-radius: 999px; background: var(--surface-2); border: 1px solid var(--border); overflow: hidden; }
.bar span { display: block; height: 100%; background: var(--accent); transition: width 0.3s; }
.steps { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; }
.steps li { padding: 4px 14px; border-radius: 999px; background: var(--surface-2); color: var(--text-muted); font-weight: 600; }
.steps li.now { background: color-mix(in srgb, var(--accent) 16%, white); color: var(--text); }
.pause { display: flex; flex-direction: column; align-items: center; gap: 10px; text-align: center; }
.pause p { margin: 0; }
@media (max-width: 560px) { .block-label { font-size: 13px; } }
</style>
