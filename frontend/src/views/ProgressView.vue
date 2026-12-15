<template>
  <div class="page-head">
    <h2>{{ summary ? `Progrès de ${summary.person.firstName}` : 'Progrès' }}</h2>
    <div v-if="summary" class="week-nav">
      <button type="button" class="secondary" aria-label="Semaine précédente" @click="move(-7)">←</button>
      <span class="week">{{ summary.label }}</span>
      <button type="button" class="secondary" aria-label="Semaine suivante" :disabled="summary.current" @click="move(7)">→</button>
    </div>
  </div>
  <p v-if="error" class="error">{{ error }}</p>

  <div v-if="summary" class="sections">
    <section v-for="s in summary.sections" :key="s.key" class="card">
      <h3><span aria-hidden="true">{{ s.icon }}</span> {{ s.title }}</h3>
      <p class="summary">{{ s.summary }}</p>
      <ul v-if="s.lines.length">
        <li v-for="(line, i) in s.lines" :key="i">{{ line }}</li>
      </ul>
    </section>
  </div>
</template>

<script setup>
// Resume hebdomadaire des progres de l'enfant : une carte par rubrique (devoirs, quiz Pokemon...).
import { onMounted, ref } from 'vue'
import api, { errorMessage } from '../services/api'

const summary = ref(null)
const error = ref('')

async function load(week) {
  try {
    summary.value = await api.getWeeklyProgress(week)
    error.value = ''
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de préparer le résumé de la semaine.')
  }
}

function move(days) {
  const start = new Date(`${summary.value.weekStart}T12:00:00`)
  start.setDate(start.getDate() + days)
  void load(start.toISOString().slice(0, 10))
}

onMounted(() => load())
</script>

<style scoped>
.week-nav { display: flex; align-items: center; gap: 10px; }
.week-nav button { min-height: 40px; padding: 6px 14px; }
.week { font-weight: 600; }
.sections { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
h3 { margin: 0 0 8px; font-size: 18px; }
.summary { font-weight: 700; font-size: 17px; margin: 0 0 8px; }
ul { margin: 0; padding-left: 20px; line-height: 1.6; }
</style>
