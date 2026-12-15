<template>
  <div class="page-head">
    <h2>Apprendre</h2>
    <PersonPicker />
  </div>
  <p v-if="error" class="error">{{ error }}</p>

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
import { onMounted, ref, watch } from 'vue'
import PersonPicker from '../components/PersonPicker.vue'
import { loadPersons, personId } from '../media'
import api, { errorMessage } from '../services/api'

const groups = ref([])
const error = ref('')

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
