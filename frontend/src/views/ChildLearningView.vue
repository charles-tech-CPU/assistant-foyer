<template>
  <div class="page-head">
    <h2><router-link to="/apprendre" class="back">←</router-link> {{ title }}</h2>
  </div>
  <p v-if="error" class="error">{{ error }}</p>

  <template v-if="info">
    <!-- Page de l'enfant : seulement ce qui encourage (taux de reussite et points a revoir : page Progres). -->
    <ul v-if="info.week.done" class="week" aria-label="Cette semaine">
      <li>⭐ {{ info.week.done }} exercice{{ info.week.done > 1 ? 's' : '' }} cette semaine</li>
      <li v-if="info.reading.words">📖 {{ info.reading.words }} mot{{ info.reading.words > 1 ? 's' : '' }} lu{{ info.reading.words > 1 ? 's' : '' }}</li>
      <li v-for="f in info.reading.faster" :key="f.step" class="faster">
        🚀 Tu lis {{ f.label }} {{ f.percent }} % plus vite qu'avant !
      </li>
    </ul>

    <div class="tabs" role="tablist" aria-label="Parties du parcours">
      <button
        v-for="t in TABS"
        :key="t.key"
        type="button"
        role="tab"
        class="tab"
        :class="{ active: tab === t.key }"
        :aria-selected="tab === t.key"
        @click="tab = t.key"
      >{{ t.label }}</button>
    </div>

    <ChildSession v-if="tab === 'seance'" @answered="refreshWeek" />

    <!-- Activite bonus, a part de la seance -->
    <ChildAdventure v-else-if="tab === 'aventure'" @answered="refreshWeek" />

    <!-- Entrainement libre, par matiere -->
    <ChildExercises v-else-if="tab === 'francais' || tab === 'maths'" :key="tab" :subject="tab" @answered="refreshWeek" />

    <!-- Sons : ajoutes au fil de l'ecole -->
    <template v-else>
      <section v-if="micSupported" class="card option">
        <label><input v-model="micEnabled" type="checkbox" /> <strong>🎙️ Micro « Lis-moi ça »</strong></label>
        <p class="muted small-text">
          Ajoute un bouton pour que la mascotte écoute l'enfant lire un mot, une phrase ou un nombre. Si elle entend mal, ce
          n'est jamais compté comme une erreur. Gratuit, mais selon le navigateur, la voix est envoyée à son éditeur pour
          être reconnue (Google pour Chrome). Réglage propre à cet appareil.
        </p>
      </section>

      <section class="card">
        <h3>{{ editing ? `Modifier le son « ${editing.grapheme} »` : 'Ajouter un son' }}</h3>
        <p class="muted small">
          Quand un nouveau son est vu en classe, ajoute-le ici : il entre tout de suite dans les exercices de français
          (et revient plus souvent au début). Les mots ne doivent utiliser que des sons déjà vus, plus les petits mots
          fréquents : {{ info.toolWords.join(', ') }}.
        </p>
        <form class="sound-form" @submit.prevent="saveSound">
          <label>Son (comme il s'écrit)
            <input v-model="form.grapheme" type="text" maxlength="20" placeholder="ch" required />
          </label>
          <label>Syllabes <span class="muted">(séparées par des espaces)</span>
            <input v-model="form.syllables" type="text" maxlength="2000" placeholder="cha che chi cho chu" />
          </label>
          <label>Mots <span class="muted">(un par ligne ou séparés par des virgules)</span>
            <textarea v-model="form.words" rows="3" maxlength="4000" placeholder="chat, chou, riche"></textarea>
          </label>
          <label>Phrases courtes <span class="muted">(une par ligne, facultatif)</span>
            <textarea v-model="form.sentences" rows="2" maxlength="4000" placeholder="Le chat joue."></textarea>
          </label>
          <div class="row">
            <button type="submit" :disabled="busy">{{ editing ? 'Enregistrer' : 'Ajouter le son' }}</button>
            <button v-if="editing" type="button" class="secondary" @click="resetForm">Annuler</button>
          </div>
        </form>
      </section>

      <h3>Sons déjà vus ({{ info.sounds.length }})</h3>
      <ul class="sounds">
        <li v-for="s in info.sounds" :key="s.id" class="card sound">
          <div class="sound-head">
            <span class="grapheme">{{ s.grapheme }}</span>
            <button v-if="canListen" type="button" class="secondary small" :aria-label="`Écouter les syllabes du son ${s.grapheme}`" @click="speak(s.syllables.join(', '), 'fr-FR')">🔊</button>
            <span class="spacer"></span>
            <button type="button" class="secondary small" @click="edit(s)">Modifier</button>
            <button v-if="removing !== s.id" type="button" class="secondary small" @click="removing = s.id">Supprimer</button>
            <button v-else type="button" class="danger small" @click="remove(s)">Confirmer la suppression</button>
          </div>
          <p v-if="s.syllables.length"><span class="label">Syllabes :</span> {{ s.syllables.join(' · ') }}</p>
          <p v-if="s.words.length"><span class="label">Mots :</span> {{ s.words.join(', ') }}</p>
          <p v-for="(p, i) in s.sentences" :key="i" class="sentence">« {{ p }} »</p>
        </li>
      </ul>
    </template>
  </template>
</template>

<script setup>
// Parcours personnalise de l'enfant : la seance du jour en blocs, l'entrainement libre (francais, maths),
// et les sons vus en classe, a ajouter au fur et a mesure. Pas de niveaux : tout vient du contenu deja vu.
import { computed, onMounted, reactive, ref } from 'vue'
import ChildAdventure from '../components/ChildAdventure.vue'
import ChildExercises from '../components/ChildExercises.vue'
import ChildSession from '../components/ChildSession.vue'
import api, { errorMessage } from '../services/api'
import { micEnabled, micSupported } from '../readAloud'
import { canSpeak, speak } from '../speech'

const TABS = [
  { key: 'seance', label: '🌟 Séance du jour' },
  { key: 'aventure', label: '🗺️ Aventure' },
  { key: 'francais', label: '📖 Français libre' },
  { key: 'maths', label: '🔢 Maths libre' },
  { key: 'sons', label: '✏️ Sons' }
]

const info = ref(null)
const tab = ref('seance')
const error = ref('')
const busy = ref(false)
const editing = ref(null)
const removing = ref(null)
const form = reactive({ grapheme: '', syllables: '', words: '', sentences: '' })
const canListen = canSpeak()

const title = computed(() => (info.value?.name ? `Parcours de ${info.value.name}` : 'Parcours personnalisé'))

async function load() {
  try {
    info.value = await api.getChildLearning()
    error.value = ''
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger le parcours.')
  }
}

async function refreshWeek() {
  try {
    const { week, reading } = await api.getChildLearning()
    Object.assign(info.value, { week, reading })
  } catch {
    // le resume de la semaine attendra le prochain chargement
  }
}

function resetForm() {
  editing.value = null
  Object.assign(form, { grapheme: '', syllables: '', words: '', sentences: '' })
}

function edit(s) {
  editing.value = s
  Object.assign(form, {
    grapheme: s.grapheme,
    syllables: s.syllables.join(' '),
    words: s.words.join('\n'),
    sentences: s.sentences.join('\n')
  })
  window.scrollTo({ top: 0, behavior: 'smooth' })
}

async function saveSound() {
  busy.value = true
  error.value = ''
  try {
    if (editing.value) await api.updateChildSound(editing.value.id, { ...form })
    else await api.addChildSound({ ...form })
    resetForm()
    await load()
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'enregistrer ce son.")
  } finally {
    busy.value = false
  }
}

async function remove(s) {
  try {
    await api.deleteChildSound(s.id)
    removing.value = null
    if (editing.value?.id === s.id) resetForm()
    await load()
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de supprimer ce son.')
  }
}

onMounted(load)
</script>

<style scoped>
.back { margin-right: 6px; }
.week { list-style: none; margin: 0 0 14px; padding: 0; display: flex; flex-wrap: wrap; gap: 8px; }
.week li { padding: 6px 14px; border-radius: 999px; background: #fff; border: 1px solid var(--border); font-weight: 600; }
.week .faster { background: #f0faf4; border-color: var(--success); }
.tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
.tab { background: #fff; color: var(--text); border: 2px solid var(--border); font-size: 17px; }
.tab.active { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, white); color: var(--text); }
.option { margin-bottom: 16px; }
.option label { display: flex; align-items: center; gap: 10px; font-size: 17px; }
.option p { margin: 8px 0 0; }
.small-text { font-size: 14px; }
.sound-form { display: flex; flex-direction: column; gap: 10px; }
.sound-form label { display: flex; flex-direction: column; gap: 4px; font-weight: 600; }
.row { display: flex; gap: 10px; flex-wrap: wrap; }
.sounds { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }
.sound p { margin: 6px 0; }
.sound-head { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.grapheme { font-size: 34px; font-weight: 800; color: var(--accent); min-width: 56px; font-family: 'Comic Sans MS', 'Segoe Print', sans-serif; }
.spacer { flex: 1; }
.label { font-weight: 600; }
.sentence { font-style: italic; }
.small { min-height: 0; padding: 4px 10px; font-size: 14px; }
.danger { background: var(--danger); }
</style>
