<template>
  <div class="runner">
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="loaded && !series.length" class="muted">Pas encore d'exercice : ajoute d'abord un son dans l'onglet « Sons ».</p>

    <!-- Fin de serie -->
    <section v-if="finished" class="card end" aria-live="polite">
      <p class="big">{{ score === series.length ? '🌟' : score >= series.length / 2 ? '👍' : '💪' }}</p>
      <p class="score">{{ score }} / {{ series.length }}</p>
      <p class="muted">{{ score === series.length ? 'Tout est juste, bravo !' : 'Bien travaillé ! Ce qui a été difficile reviendra plus souvent.' }}</p>
      <button type="button" @click="load">Encore une série</button>
    </section>

    <!-- Exercice en cours -->
    <section v-else-if="current" class="card exercise">
      <div class="steps" aria-hidden="true">
        <span v-for="(e, i) in series" :key="i" :class="{ done: i < index, now: i === index }"></span>
      </div>
      <p class="instruction">{{ current.instruction }}</p>

      <button v-if="current.say && canListen" type="button" class="listen" aria-label="Écouter" @click="say(current.say)">🔊 Écouter</button>
      <p v-if="current.say && !canListen" class="muted">La voix n'est pas disponible sur cet appareil.</p>
      <p v-if="current.show" class="show" :class="{ long: current.show.length > 14 }">{{ current.show }}</p>

      <!-- Lecture : auto-evaluation -->
      <div v-if="current.input === 'self' && !result" class="row">
        <button type="button" class="good" @click="send({ known: true })">✓ Je sais lire</button>
        <button type="button" class="secondary" @click="send({ known: false })">Pas encore</button>
      </div>

      <!-- Ecoute : choisir ce qu'on entend -->
      <div v-else-if="current.input === 'choice'" class="row choices">
        <button
          v-for="c in current.choices"
          :key="c"
          type="button"
          class="choice"
          :class="choiceClass(c)"
          :disabled="!!result || busy"
          @click="send({ answer: c })"
        >{{ c }}</button>
      </div>

      <!-- Reponse a ecrire -->
      <form v-else-if="current.input !== 'self'" class="row" @submit.prevent="send({ answer: typed })">
        <label class="sr-only" for="child-answer">Ta réponse</label>
        <input
          id="child-answer"
          ref="field"
          v-model="typed"
          type="text"
          :inputmode="current.input === 'number' ? 'numeric' : 'text'"
          autocomplete="off"
          autocapitalize="off"
          spellcheck="false"
          maxlength="300"
          :disabled="!!result"
          class="answer"
        />
        <button v-if="!result" type="submit" :disabled="busy || !typed.trim()">Vérifier</button>
      </form>

      <div v-if="result" class="feedback" :class="result.correct ? 'ok' : 'ko'" aria-live="polite">
        <template v-if="current.input === 'self'">
          <strong>{{ result.correct ? 'Super !' : "On s'entraînera encore." }}</strong>
          <button v-if="canListen" type="button" class="secondary small" @click="say(current.say)">🔊 Écouter le mot</button>
        </template>
        <template v-else-if="result.correct">
          <strong>✓ Bravo !</strong>
          <span v-if="result.note"> {{ result.note }}</span>
        </template>
        <template v-else>
          <strong>✗ La bonne réponse :</strong> <span class="expected">{{ result.expected[0] }}</span>
          <button v-if="canListen && current.subject === 'francais'" type="button" class="secondary small" @click="say(result.expected[0])">🔊</button>
        </template>
        <div><button ref="next" type="button" @click="nextOne">{{ index + 1 < series.length ? 'Suivant →' : 'Voir mon score' }}</button></div>
      </div>
    </section>
  </div>
</template>

<script setup>
// Une serie d'exercices du parcours de l'enfant, un a la fois, en grand : la voix lit ce qu'il faut entendre,
// le serveur corrige (fautes de frappe tolerees, accents signales) et garde le resultat pour le suivi.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import api, { errorMessage } from '../services/api'
import { canSpeak, speak } from '../speech'

const props = defineProps({ subject: { type: String, required: true } })
const emit = defineEmits(['answered'])

const series = ref([])
const index = ref(0)
const typed = ref('')
const result = ref(null)
const score = ref(0)
const busy = ref(false)
const loaded = ref(false)
const error = ref('')
const field = ref(null)
const next = ref(null)

const canListen = canSpeak()
const current = computed(() => series.value[index.value])
const finished = computed(() => loaded.value && series.value.length > 0 && index.value >= series.value.length)

const say = text => speak(text, 'fr-FR')

function choiceClass(c) {
  if (!result.value) return {}
  if (c === result.value.expected[0]) return 'right'
  return c === typed.value ? 'wrong' : ''
}

async function show() {
  typed.value = ''
  result.value = null
  await nextTick()
  if (current.value?.say && current.value.input !== 'self') say(current.value.say)
  field.value?.focus()
}

async function load() {
  error.value = ''
  loaded.value = false
  try {
    series.value = await api.getChildExercises(props.subject)
    index.value = 0
    score.value = 0
  } catch (e) {
    series.value = []
    error.value = errorMessage(e, 'Impossible de préparer les exercices.')
  } finally {
    loaded.value = true
  }
  await show()
}

async function send({ answer = '', known = null }) {
  if (busy.value || result.value) return
  busy.value = true
  typed.value = answer || typed.value
  try {
    const e = current.value
    result.value = await api.answerChildExercise({ subject: e.subject, kind: e.kind, data: e.data, answer, known })
    if (result.value.correct) score.value += 1
    emit('answered')
    await nextTick()
    next.value?.focus()
  } catch (err) {
    error.value = errorMessage(err, "Impossible de corriger.")
  } finally {
    busy.value = false
  }
}

async function nextOne() {
  index.value += 1
  await show()
}

watch(() => props.subject, () => { void load() })
onMounted(load)
</script>

<style scoped>
.exercise { display: flex; flex-direction: column; align-items: center; gap: 14px; text-align: center; padding: 24px 18px; }
.steps { display: flex; gap: 6px; }
.steps span { width: 22px; height: 8px; border-radius: 999px; background: var(--surface-2); border: 1px solid var(--border); }
.steps span.done { background: var(--accent); border-color: var(--accent); }
.steps span.now { background: color-mix(in srgb, var(--accent) 40%, white); }
.instruction { font-size: 20px; font-weight: 700; margin: 0; }
.show {
  font-size: 56px; font-weight: 700; letter-spacing: 0.06em; margin: 6px 0;
  font-family: 'Comic Sans MS', 'Segoe Print', 'Trebuchet MS', sans-serif;
}
.show.long { font-size: 34px; letter-spacing: 0.02em; }
.listen { font-size: 22px; padding: 14px 26px; }
.row { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; align-items: center; }
.answer { font-size: 28px; text-align: center; min-width: min(100%, 360px); font-family: 'Comic Sans MS', 'Segoe Print', sans-serif; }
.choices { gap: 12px; }
.choice {
  font-size: 32px; min-width: 96px; min-height: 72px; background: #fff; color: var(--text);
  border: 2px solid var(--border); font-family: 'Comic Sans MS', 'Segoe Print', sans-serif;
}
.choice.right { border-color: var(--success); background: #f0faf4; }
.choice.wrong { border-color: var(--danger); background: #fdf1f1; }
.good { background: var(--success); }
.feedback { font-size: 20px; display: flex; flex-direction: column; gap: 10px; align-items: center; }
.feedback.ok strong { color: var(--success); }
.feedback.ko strong { color: var(--danger); }
.expected { font-weight: 700; font-size: 26px; }
.small { min-height: 0; padding: 4px 10px; font-size: 16px; }
.end { text-align: center; }
.big { font-size: 56px; margin: 0; }
.score { font-size: 32px; font-weight: 800; margin: 4px 0; }
</style>
