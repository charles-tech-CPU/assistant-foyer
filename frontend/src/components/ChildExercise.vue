<template>
  <div class="exercise">
    <!-- La mascotte donne la consigne, puis reagit a la reponse -->
    <MascotFriend small :mood="mood"><span aria-live="polite">{{ result ? reaction : hint || exercise.instruction }}</span></MascotFriend>

    <button v-if="exercise.say && canListen" type="button" class="listen" :class="{ secondary: reading }" @click="hear">🔊 Écouter</button>
    <p v-if="exercise.say && !canListen && !reading" class="muted">La voix n'est pas disponible sur cet appareil.</p>
    <p v-if="exercise.show" class="show" :class="{ long: exercise.show.length > 14, letter: exercise.kind === 'lettre' }">{{ exercise.show }}</p>

    <!-- Lecture : "J'ai lu" arrete le chronometre (jamais montre) et fait entendre le modele, puis on se dit si c'etait ca -->
    <template v-if="reading && !result">
      <div v-if="!hasRead" class="row">
        <button ref="field" type="button" class="good" :disabled="listening" @click="stopReading">✓ J'ai lu !</button>
        <button v-if="canRead" type="button" class="mic" :class="{ listening }" :aria-pressed="listening" @click="readToMe">
          {{ listening ? '👂 Je t’écoute…' : '🎙️ Lis-moi ça' }}
        </button>
      </div>
      <div v-else class="row">
        <button type="button" class="good" :disabled="busy" @click="send({ known: true })">✓ J'ai bien lu</button>
        <button type="button" class="secondary" :disabled="busy" @click="send({ known: false })">Pas encore</button>
        <button v-if="canRead" type="button" class="mic" :disabled="busy" @click="readToMe">🎙️ Recommencer</button>
      </div>
    </template>

    <!-- Choisir ce qu'on entend -->
    <div v-else-if="exercise.input === 'choice'" class="row">
      <button
        v-for="c in exercise.choices"
        :key="c"
        type="button"
        class="choice"
        :class="choiceClass(c)"
        :disabled="!!result || busy"
        @click="send({ answer: c })"
      >{{ c }}</button>
    </div>

    <ColumnOperation v-else-if="exercise.input === 'column'" v-bind="exercise.data" :disabled="!!result || busy" @answer="send({ answer: $event })" />

    <!-- Reponse a ecrire -->
    <form v-else-if="!reading" class="row" @submit.prevent="send({ answer: typed })">
      <label class="sr-only" for="child-answer">Ta réponse</label>
      <input
        id="child-answer"
        ref="field"
        v-model="typed"
        type="text"
        :inputmode="exercise.input === 'number' ? 'numeric' : 'text'"
        autocomplete="off"
        autocapitalize="off"
        spellcheck="false"
        maxlength="300"
        :disabled="!!result"
        class="answer"
      />
      <button v-if="!result" type="submit" :disabled="busy || !typed.trim()">Vérifier</button>
    </form>

    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <div v-if="result" class="feedback" aria-live="polite">
      <span v-if="result.correct && result.note">{{ result.note }}</span>
      <template v-else-if="!result.correct && !reading">
        <span>C'était : <span class="expected">{{ result.expected[0] }}</span></span>
        <button v-if="canListen && exercise.subject === 'francais'" type="button" class="secondary small" aria-label="Écouter la réponse" @click="say(result.expected[0])">🔊</button>
      </template>
      <div><button ref="next" type="button" @click="emit('next')">{{ last ? 'Terminer' : 'Suivant →' }}</button></div>
    </div>
  </div>
</template>

<script setup>
// Un exercice de l'enfant, en grand : la voix lit ce qu'il faut entendre, le serveur corrige (fautes de frappe
// tolerees, accents signales) et garde le resultat pour le suivi. A monter avec une :key par exercice.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import ColumnOperation from './ColumnOperation.vue'
import MascotFriend from './MascotFriend.vue'
import { mascotSays } from '../mascot'
import api, { errorMessage } from '../services/api'
import { micEnabled, soundsRight } from '../readAloud'
import { canSpeak, listen, speak, stopSpeaking } from '../speech'

const props = defineProps({
  exercise: { type: Object, required: true },
  last: { type: Boolean, default: false },
  // Seance du jour : { sessionId, position }, pour reprendre plus tard au bon endroit.
  place: { type: Object, default: null }
})
const emit = defineEmits(['answered', 'next'])

const typed = ref('')
const hasRead = ref(false)
const result = ref(null)
const reaction = ref('')
const busy = ref(false)
const error = ref('')
const field = ref(null)
const next = ref(null)

const canListen = canSpeak()
const reading = computed(() => props.exercise.input === 'self')
const mood = computed(() => {
  if (!result.value) return 'idle'
  return result.value.correct ? 'happy' : 'cheer'
})
const say = text => speak(text, 'fr-FR')

// Temps de reponse : sans valeur si la page a ete quittee ou si le modele a ete ecoute avant de lire.
let startedAt = 0
let duration = null
let timeIsValid = true
const elapsed = () => (timeIsValid ? Math.round(performance.now() - startedAt) : null)
function onVisibility() {
  if (document.hidden) timeIsValid = false
}

function hear() {
  if (reading.value && !hasRead.value) timeIsValid = false
  say(props.exercise.say)
}

// « Lis-moi ça » (option) : la mascotte ecoute. Reconnu : c'est gagne. Sinon, jamais une erreur : on dit que
// c'est elle qui a mal entendu, et l'enfant valide lui-meme. Le temps n'est pas garde (attente du micro).
const LISTENED = ['lecture', 'mot', 'phrase', 'nombre_lu']
const canRead = computed(() => micEnabled.value && LISTENED.includes(props.exercise.kind))
const listening = ref(false)
const hint = ref('')
let stopListening = null

function readToMe() {
  if (listening.value) {
    stopListening?.()
    return
  }
  stopSpeaking()
  timeIsValid = false
  hasRead.value = false
  hint.value = 'Je t’écoute, vas-y !'
  listening.value = true
  let understood = false
  stopListening = listen({
    alternatives: 5,
    onFinal: (_, transcripts) => {
      understood = soundsRight([props.exercise.show, props.exercise.say], transcripts)
    },
    onError: code => {
      if (code === 'not-allowed' || code === 'service-not-allowed') hint.value = 'Le micro est fermé. Dis-moi : tu as bien lu ?'
    },
    onEnd: () => {
      listening.value = false
      stopListening = null
      if (understood) {
        void send({ known: true })
        return
      }
      if (hint.value.startsWith('Je t’écoute')) hint.value = 'Oups, mes oreilles ont mal entendu ! Tu as bien lu ?'
      hasRead.value = true
    }
  })
}

function stopReading() {
  duration = elapsed()
  hasRead.value = true
  say(props.exercise.say)
}

function choiceClass(c) {
  if (!result.value) return {}
  if (c === result.value.expected[0]) return 'right'
  return c === typed.value ? 'wrong' : ''
}

async function send({ answer = '', known = null }) {
  if (busy.value || result.value) return
  busy.value = true
  error.value = ''
  if (!reading.value) duration = elapsed()
  if (props.exercise.input === 'choice') typed.value = answer
  const { subject, kind, data } = props.exercise
  try {
    const corrected = await api.answerChildExercise({ subject, kind, data, answer, known, durationMs: duration, ...props.place })
    reaction.value = mascotSays(corrected.correct)
    result.value = corrected
    emit('answered', result.value)
    await nextTick()
    next.value?.focus()
  } catch (e) {
    error.value = errorMessage(e, "La réponse n'est pas partie, réessaie.")
  } finally {
    busy.value = false
  }
}

onMounted(() => {
  document.addEventListener('visibilitychange', onVisibility)
  startedAt = performance.now()
  if (props.exercise.say && !reading.value) say(props.exercise.say)
  field.value?.focus()
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', onVisibility)
  stopListening?.()
})
</script>

<style scoped>
.exercise { display: flex; flex-direction: column; align-items: center; gap: 14px; text-align: center; width: 100%; }
.show {
  font-size: 56px; font-weight: 700; letter-spacing: 0.06em; margin: 6px 0;
  font-family: 'Comic Sans MS', 'Segoe Print', 'Trebuchet MS', sans-serif;
}
/* Une lettre seule : polices ou le « l » ne se confond pas avec une barre */
.show.letter { font-size: 84px; line-height: 1.3; font-family: 'Segoe Print', Georgia, serif; }
.show.long { font-size: 34px; letter-spacing: 0.02em; }
.listen { font-size: 22px; padding: 14px 26px; }
.listen.secondary { font-size: 16px; padding: 8px 16px; }
.row { display: flex; gap: 12px; flex-wrap: wrap; justify-content: center; align-items: center; }
.answer { font-size: 28px; text-align: center; min-width: min(100%, 360px); font-family: 'Comic Sans MS', 'Segoe Print', sans-serif; }
.choice {
  font-size: 32px; min-width: 96px; min-height: 72px; background: #fff; color: var(--text);
  border: 2px solid var(--border); font-family: 'Comic Sans MS', 'Segoe Print', sans-serif;
}
.choice.right { border-color: var(--success); background: #f0faf4; opacity: 1; }
.choice.wrong { border-color: var(--warning-border); background: var(--warning-bg); }
.good { background: var(--success); font-size: 20px; }
.mic { background: #fff; color: var(--text); border: 2px solid var(--accent); font-size: 18px; }
.mic.listening { background: color-mix(in srgb, var(--accent) 16%, white); }
.feedback { font-size: 20px; display: flex; flex-direction: column; gap: 10px; align-items: center; }
.expected { font-weight: 700; font-size: 26px; }
.small { min-height: 0; padding: 4px 10px; font-size: 16px; }
</style>
