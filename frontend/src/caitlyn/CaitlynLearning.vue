<template>
  <p v-if="error" class="error">{{ error }}</p>
  <template v-if="info">
    <ul v-if="info.week.done" class="week" aria-label="Cette semaine">
      <li>⭐ {{ info.week.done }} exercice{{ info.week.done > 1 ? 's' : '' }} cette semaine</li>
      <li v-if="info.reading.words">📖 {{ info.reading.words }} mot{{ info.reading.words > 1 ? 's' : '' }} lu{{ info.reading.words > 1 ? 's' : '' }}</li>
      <li v-for="f in info.reading.faster" :key="f.step">🚀 Tu lis {{ f.label }} {{ f.percent }} % plus vite qu'avant !</li>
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
    <ChildExercises v-else :key="tab" :subject="tab" @answered="refreshWeek" />

    <!-- Reglage de cet appareil (la tablette) : le micro "Lis-moi ca" -->
    <label v-if="micSupported" class="mic">
      <input v-model="micEnabled" type="checkbox" /> 🎙️ Micro « Lis-moi ça »
    </label>
  </template>
</template>

<script setup>
// "Lecture et nombres" de l'appli de l'enfant : la seance du jour et l'entrainement libre, comme dans l'onglet
// Apprendre, sans la gestion des sons (reservee aux parents) ni lien vers le reste de l'assistant.
import { onMounted, ref } from 'vue'
import ChildExercises from '../components/ChildExercises.vue'
import ChildSession from '../components/ChildSession.vue'
import api, { errorMessage } from '../services/api'
import { micEnabled, micSupported } from '../readAloud'

const emit = defineEmits(['loaded'])
const TABS = [
  { key: 'seance', label: '🌟 Séance du jour' },
  { key: 'francais', label: '📖 Français' },
  { key: 'maths', label: '🔢 Maths' }
]
const tab = ref('seance')
const info = ref(null)
const error = ref('')

async function refreshWeek() {
  try {
    info.value = await api.getChildLearning()
    emit('loaded', info.value)
  } catch (e) {
    if (!info.value) error.value = errorMessage(e, 'Impossible de charger le parcours.')
  }
}

onMounted(refreshWeek)
</script>

<style scoped>
.week { list-style: none; padding: 0; margin: 0 0 16px; display: flex; flex-wrap: wrap; gap: 8px; }
.week li { padding: 8px 14px; border-radius: 999px; background: #fff; border: 2px solid #fbcfe8; font-weight: 600; }
.tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 16px; }
.tab { background: #fff; color: var(--text); border: 2px solid var(--border); font-size: 18px; }
.tab.active { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 12%, white); }
.mic { display: flex; align-items: center; gap: 8px; margin-top: 24px; color: var(--text-muted); font-size: 15px; }
</style>
