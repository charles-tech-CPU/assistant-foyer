<template>
  <div class="page-head">
    <h2>
      <router-link :to="`/apprendre/${subjectKey}`" class="back">←</router-link>
      {{ lesson ? `${lesson.subject.icon} ${lesson.title}` : 'Leçon' }}
    </h2>
    <PersonPicker />
  </div>
  <p v-if="error" class="error">{{ error }}</p>

  <template v-if="lesson">
    <p class="muted">{{ lesson.subject.label }} · {{ lesson.level.label }}</p>
    <!-- Contenu a verifier (fon) : l'avertissement est porte par chaque phrase pas encore corrigee. -->
    <p v-if="lesson.subject.correctable && lesson.items.length" class="muted small">
      Phrases vérifiées par une locutrice native : {{ verified }} / {{ lesson.items.length }}
    </p>

    <!-- Lecon -->
    <section class="card">
      <h3>La leçon</h3>
      <p>{{ lesson.intro }}</p>
      <table v-if="lesson.items.length" class="items">
        <thead>
          <tr><th scope="col">Français</th><th scope="col">{{ lesson.subject.label }}</th></tr>
        </thead>
        <tbody>
          <template v-for="(item, i) in lesson.items" :key="item.key ?? i">
            <tr>
              <td>{{ item.fr }}</td>
              <td>
                <span class="target">{{ item.target.join(' · ') }}</span>
                <!-- Phrase corrigee : l'enregistrement de la locutrice ; sinon la voix du navigateur (si la langue en a une). -->
                <button
                  v-if="item.hasAudio"
                  type="button"
                  class="secondary listen"
                  :aria-label="`Écouter ${item.target[0]}`"
                  @click="playRecording(item)"
                >🔊</button>
                <button
                  v-else-if="canListen"
                  type="button"
                  class="secondary listen"
                  :aria-label="`Écouter ${item.target[0]}`"
                  @click="speak(item.target[0], lesson.subject.speech)"
                >🔊</button>
                <span v-if="item.note" class="muted note">{{ item.note }}</span>
                <span v-if="lesson.subject.toVerify && !item.corrected" class="to-verify" :title="lesson.subject.toVerify">
                  ⚠️ à vérifier
                </span>
                <span v-else-if="item.corrected" class="verified">✓ vérifiée</span>
                <button
                  v-if="lesson.subject.correctable && item.key && editing !== item.key"
                  type="button"
                  class="secondary fix"
                  @click="editing = item.key"
                >Corriger</button>
              </td>
            </tr>
            <tr v-if="editing === item.key">
              <td colspan="2">
                <PhraseCorrection
                  :item="item"
                  :language-label="lesson.subject.label"
                  :saving="saving"
                  @save="saveCorrection(item, $event)"
                  @cancel="editing = null"
                />
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </section>

    <!-- Exercice -->
    <section class="card">
      <h3>L'exercice <span class="muted small">({{ lesson.questions.length }} questions, réussi à {{ lesson.passPercent }} %)</span></h3>
      <form class="questions" @submit.prevent="correct">
        <fieldset v-for="q in lesson.questions" :key="q.index" class="question" :class="resultClass(q.index)">
          <legend>{{ q.index + 1 }}. {{ q.prompt }}</legend>
          <div v-if="q.kind === 'choice'" class="choices">
            <button
              v-for="c in q.choices"
              :key="c"
              type="button"
              class="choice"
              :class="{ picked: answers[q.index] === c }"
              :aria-pressed="answers[q.index] === c"
              :disabled="!!result"
              @click="answers[q.index] = c"
            >{{ c }}</button>
          </div>
          <template v-else>
            <label class="sr-only" :for="`answer-${q.index}`">Ta réponse à la question {{ q.index + 1 }}</label>
            <input
              :id="`answer-${q.index}`"
              v-model="answers[q.index]"
              type="text"
              autocomplete="off"
              autocapitalize="off"
              spellcheck="false"
              maxlength="200"
              :disabled="!!result"
            />
          </template>

          <div v-if="result" class="correction">
            <template v-if="result.results[q.index].correct">
              <strong class="ok">✓ Juste</strong>
              <span v-if="result.results[q.index].note"> — {{ result.results[q.index].note }}</span>
            </template>
            <template v-else>
              <strong class="ko">✗ La réponse :</strong> {{ result.results[q.index].expected.join(' ou ') }}
            </template>
            <p v-if="result.results[q.index].explanation" class="muted explanation">{{ result.results[q.index].explanation }}</p>
          </div>
        </fieldset>

        <div v-if="!result" class="actions">
          <button type="submit" :disabled="busy">Corriger</button>
          <span class="muted small">{{ answered }} / {{ lesson.questions.length }} réponses</span>
        </div>
      </form>

      <div v-if="result" class="result" aria-live="polite">
        <p class="score" :class="result.passed ? 'ok' : 'ko'">
          {{ result.score }} % ({{ result.correct }} / {{ result.total }})
          — {{ result.passed ? 'leçon réussie !' : `il faut ${lesson.passPercent} % pour la réussir` }}
        </p>
        <p v-if="result.newLevel" class="new-level">🎉 Niveau {{ result.newLevel }} débloqué !</p>
        <p class="muted small">Meilleur score : {{ result.bestScore }} %</p>
        <div class="actions">
          <button type="button" @click="restart">Recommencer</button>
          <router-link :to="`/apprendre/${subjectKey}`" class="button-link">Retour aux leçons</router-link>
        </div>
      </div>
    </section>
  </template>
</template>

<script setup>
// Une lecon : contenu (vocabulaire a ecouter) puis exercice corrige par le serveur, score enregistre.
import { computed, onMounted, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import PhraseCorrection from '../components/PhraseCorrection.vue'
import { loadPersons, personId } from '../media'
import api, { errorMessage } from '../services/api'
import { canSpeak, speak } from '../speech'

const props = defineProps({
  subjectKey: { type: String, required: true },
  lessonKey: { type: String, required: true }
})

const lesson = ref(null)
const answers = ref([])
const result = ref(null)
const busy = ref(false)
const error = ref('')

const editing = ref(null)
const saving = ref(false)
const verified = computed(() => lesson.value?.items.filter(i => i.corrected).length ?? 0)

// Correction envoyee : la lecon revient avec les textes corriges, et l'exercice (reconstruit) repart a zero.
async function saveCorrection(item, correction) {
  saving.value = true
  try {
    lesson.value = await api.correctPhrase(props.subjectKey, props.lessonKey, item.key, personId.value, correction)
    answers.value = lesson.value.questions.map(() => '')
    result.value = null
    editing.value = null
    error.value = ''
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'enregistrer la correction.")
  } finally {
    saving.value = false
  }
}

let player = null
function playRecording(item) {
  player?.pause()
  player = new Audio(api.phraseAudioUrl(item.key, item.correctedAt))
  player.play().catch(() => { error.value = "Impossible de lire l'enregistrement." })
}

const canListen = computed(() => canSpeak() && !!lesson.value?.subject.speech)
const answered = computed(() => answers.value.filter(a => a && String(a).trim()).length)

function resultClass(index) {
  if (!result.value) return {}
  return result.value.results[index].correct ? 'right' : 'wrong'
}

function restart() {
  result.value = null
  answers.value = lesson.value.questions.map(() => '')
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function correct() {
  busy.value = true
  try {
    result.value = await api.answerLesson(props.subjectKey, props.lessonKey, personId.value, answers.value)
    error.value = ''
  } catch (e) {
    error.value = errorMessage(e, "Impossible de corriger l'exercice.")
  } finally {
    busy.value = false
  }
}

async function load() {
  if (!personId.value) return
  result.value = null
  try {
    lesson.value = await api.getLesson(props.subjectKey, props.lessonKey, personId.value)
    answers.value = lesson.value.questions.map(() => '')
    error.value = ''
  } catch (e) {
    lesson.value = null
    error.value = errorMessage(e, 'Impossible de charger cette leçon.')
  }
}

watch([personId, () => props.lessonKey], () => { void load() })
onMounted(async () => {
  try {
    await loadPersons()
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger les personnes (calendrier injoignable).')
    return
  }
  await load()
})
</script>

<style scoped>
.back { margin-right: 6px; }
.card { margin-bottom: 16px; }
.card h3 { margin-top: 0; }
.items { width: 100%; border-collapse: collapse; }
.items th, .items td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
.target { font-weight: 700; }
.listen { min-height: 0; padding: 2px 8px; margin-left: 8px; font-size: 16px; }
.fix { min-height: 0; padding: 2px 10px; margin-left: 8px; font-size: 14px; }
.to-verify { display: inline-block; margin-left: 8px; padding: 1px 8px; border-radius: 999px; font-size: 13px; font-weight: 600; background: var(--warning-bg); border: 1px solid var(--warning-border); }
.verified { display: inline-block; margin-left: 8px; font-size: 13px; font-weight: 700; color: var(--success); }
.note { display: block; font-size: 14px; margin-top: 2px; }
.questions { display: flex; flex-direction: column; gap: 12px; }
.question { border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; margin: 0; }
.question legend { font-weight: 700; padding: 0 4px; }
.question.right { border-color: var(--success); background: #f0faf4; }
.question.wrong { border-color: var(--danger); background: #fdf1f1; }
.question input { width: 100%; margin-top: 6px; }
.choices { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 6px; }
.choice { background: var(--surface-2); border: 2px solid var(--border); color: var(--text); font-weight: 500; min-height: 44px; text-align: left; }
.choice.picked { border-color: var(--primary); background: var(--primary-soft); color: var(--primary); font-weight: 700; }
.correction { margin-top: 8px; }
.explanation { margin: 4px 0 0; font-size: 14px; }
.ok { color: var(--success); }
.ko { color: var(--danger); }
.actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 6px; }
.score { font-size: 22px; font-weight: 700; margin: 12px 0 4px; }
.new-level { font-size: 18px; font-weight: 700; color: var(--primary); }
.button-link { padding: 10px 16px; border: 1px solid var(--border); border-radius: 10px; background: var(--surface-2); color: var(--text); font-weight: 600; }
.small { font-size: 14px; }
</style>
