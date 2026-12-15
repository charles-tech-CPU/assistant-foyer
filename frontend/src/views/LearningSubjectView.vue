<template>
  <div class="page-head">
    <h2><router-link to="/apprendre" class="back">←</router-link> {{ subject ? `${subject.icon} ${subject.label}` : 'Apprendre' }}</h2>
    <PersonPicker />
  </div>
  <p v-if="error" class="error">{{ error }}</p>

  <template v-if="subject">
    <p v-if="subject.toVerify" class="warning">⚠️ {{ subject.toVerify }}</p>
    <p class="muted">
      {{ subject.description }} Une leçon est réussie à partir de {{ subject.passPercent }} % de bonnes réponses ;
      le niveau suivant s'ouvre quand toutes les leçons du niveau sont réussies.
    </p>

    <section v-for="level in subject.levels" :key="level.key" class="card level" :class="{ locked: !level.unlocked }">
      <h3>
        {{ level.label }}
        <span v-if="level.done" class="badge ok">✓ terminé</span>
        <span v-else-if="level.comingSoon" class="badge">à venir</span>
        <span v-else-if="!level.unlocked" class="badge">🔒 verrouillé</span>
      </h3>
      <p v-if="level.comingSoon" class="muted">Pas encore de leçon pour ce niveau.</p>
      <ul v-else class="lessons">
        <li v-for="lesson in level.lessons" :key="lesson.key">
          <router-link v-if="level.unlocked" :to="`/apprendre/${subject.key}/${lesson.key}`" class="lesson">
            <span>{{ lesson.passed ? '✅' : '📘' }} {{ lesson.title }}</span>
            <span class="muted small">
              {{ lesson.questionCount }} questions
              <template v-if="lesson.bestScore !== null"> · meilleur score {{ lesson.bestScore }} %</template>
            </span>
          </router-link>
          <span v-else class="lesson disabled">
            <span>🔒 {{ lesson.title }}</span>
            <span class="muted small">{{ lesson.questionCount }} questions</span>
          </span>
        </li>
      </ul>
    </section>
  </template>
</template>

<script setup>
// Une matiere : ses niveaux (ouverts ou non) et ses lecons, avec les scores de la personne choisie.
import { onMounted, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import { loadPersons, personId } from '../media'
import api, { errorMessage } from '../services/api'

const props = defineProps({ subjectKey: { type: String, required: true } })

const subject = ref(null)
const error = ref('')

async function load() {
  if (!personId.value) return
  try {
    subject.value = await api.getLearningSubject(props.subjectKey, personId.value)
    error.value = ''
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de charger cette matière.')
  }
}

watch([personId, () => props.subjectKey], () => { void load() })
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
.warning { background: var(--warning-bg); border: 1px solid var(--warning-border); border-radius: 10px; padding: 10px 14px; font-weight: 600; }
.level { margin-bottom: 14px; }
.level h3 { margin: 0 0 10px; display: flex; align-items: center; gap: 10px; }
.level.locked { opacity: 0.65; }
.badge { font-size: 13px; font-weight: 600; padding: 2px 10px; border-radius: 999px; background: var(--surface-2); color: var(--text-muted); }
.badge.ok { background: #e3f5ea; color: var(--success); }
.lessons { list-style: none; padding: 0; margin: 0; display: grid; gap: 8px; }
.lesson {
  display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 12px 14px; border: 1px solid var(--border); border-radius: 10px; color: var(--text); font-weight: 600;
}
a.lesson:hover { border-color: var(--primary); }
.lesson.disabled { cursor: not-allowed; }
.small { font-size: 14px; font-weight: 400; }
</style>
