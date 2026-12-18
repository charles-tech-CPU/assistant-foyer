<template>
  <div class="page-head">
    <h2>Apprendre</h2>
    <PersonPicker />
  </div>
  <p v-if="error" class="error">{{ error }}</p>

  <!-- Parcours personnalise de l'enfant : pas de niveaux, contenu ajoute au fil de l'ecole -->
  <section v-if="child" class="group">
    <h3>{{ child.name || 'Parcours personnalisé' }}</h3>
    <div class="subjects">
      <router-link to="/apprendre/enfant" class="card subject child">
        <div class="subject-head">
          <span class="icon" aria-hidden="true">🌈</span>
          <strong>Lecture et nombres</strong>
        </div>
        <span class="muted small">Français par les sons ({{ child.sounds.length }} sons vus) et les nombres, avec la voix.</span>
        <span class="small">
          <template v-if="child.week.done">
            Cette semaine : {{ child.week.done }} exercice{{ child.week.done > 1 ? 's' : '' }},
            {{ Math.round((100 * child.week.correct) / child.week.done) }} % de réussite
          </template>
          <template v-else>Pas encore d'exercice cette semaine.</template>
        </span>
      </router-link>
      <router-link to="/apprendre/aventure" class="card subject child">
        <div class="subject-head">
          <span class="icon" aria-hidden="true">🗺️</span>
          <strong>Aventure</strong>
        </div>
        <span class="muted small">Une histoire à lire, des choix à faire et un dé à lancer.</span>
        <span v-if="adventureStatus" class="small">{{ adventureStatus }}</span>
      </router-link>
    </div>
  </section>

  <section v-for="group in groups" :key="group.key" class="group">
    <h3>{{ group.label }}</h3>
    <div class="subjects">
      <router-link v-for="s in group.subjects" :key="s.key" :to="`/apprendre/${s.key}`" class="card subject">
        <div class="subject-head">
          <span class="icon" :class="{ code: s.category === 'langues' }" aria-hidden="true">{{ s.icon }}</span>
          <strong>{{ s.label }}</strong>
          <span v-if="s.toVerify" class="to-verify" :title="s.toVerify">à vérifier</span>
        </div>
        <span class="muted small">{{ s.description }}</span>
        <div class="progress" role="progressbar" :aria-valuenow="s.percent" aria-valuemin="0" aria-valuemax="100" :aria-label="`Progression en ${s.label}`">
          <span :style="{ width: `${s.percent}%` }"></span>
        </div>
        <span class="small">
          Leçons réussies : {{ s.passed }} / {{ s.total }}
          <template v-if="s.currentLevel"> · niveau {{ s.currentLevel }}</template>
          <template v-else-if="s.total && s.passed === s.total"> · tout est réussi 🎉</template>
        </span>
      </router-link>
    </div>
  </section>
</template>

<script setup>
// Matieres d'apprentissage (langues, bureautique) avec la progression de la personne choisie.
import { computed, onMounted, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import { loadPersons, personId } from '../media'
import api, { errorMessage } from '../services/api'

const groups = ref([])
const child = ref(null)
const stories = ref([])
const error = ref('')

// Ou en est l'aventure : l'histoire commencee, sinon la premiere a decouvrir.
const adventureStatus = computed(() => {
  const started = stories.value.find(s => s.chapter && !s.finished)
  if (started) return `En cours : ${started.chapter}`
  const fresh = stories.value.find(s => !s.chapter)
  if (fresh) return `À découvrir : ${fresh.title}`
  return stories.value.length ? 'Aventure finie, bravo !' : ''
})

async function load() {
  if (!personId.value) return
  try {
    groups.value = await api.getLearningSubjects(personId.value)
    error.value = ''
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger les matières.')
  }
}

watch(personId, () => { void load() })
onMounted(async () => {
  api.getChildLearning().then(data => { child.value = data }).catch(() => { child.value = null })
  api.getAdventures().then(data => { stories.value = data.stories }).catch(() => { stories.value = [] })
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
.group h3 { margin: 18px 0 10px; }
.subjects { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 14px; }
.subject { display: flex; flex-direction: column; gap: 8px; color: var(--text); }
.subject:hover { border-color: var(--primary); }
.subject.child { border-top-color: #ec4899; }
.subject-head { display: flex; align-items: center; gap: 8px; font-size: 18px; }
.icon { font-size: 26px; }
.icon.code {
  font-size: 13px; font-weight: 800; letter-spacing: 0.04em; padding: 4px 8px; border-radius: 8px;
  background: var(--primary-soft); color: var(--primary);
}
.to-verify {
  margin-left: auto; font-size: 12px; font-weight: 700; padding: 2px 8px; border-radius: 999px;
  background: var(--warning-bg); border: 1px solid var(--warning-border);
}
.progress { height: 10px; border-radius: 999px; background: var(--surface-2); overflow: hidden; }
.progress span { display: block; height: 100%; background: var(--success); }
.small { font-size: 14px; }
</style>
