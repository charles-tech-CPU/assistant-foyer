<template>
  <div class="page-head">
    <div>
      <h2>{{ greeting }}</h2>
      <p v-if="brief" class="muted">Brief du {{ longDate(brief.day) }}, préparé à {{ time(brief.generatedAt) }}.</p>
    </div>
    <button class="secondary" :disabled="loading" @click="regenerate">
      {{ loading ? 'Préparation…' : 'Actualiser' }}
    </button>
  </div>

  <p v-if="error" class="error">{{ error }}</p>
  <p v-else-if="!brief" class="muted">Chargement du brief…</p>

  <section v-if="brief && (brief.intro || writingIntro)" class="card intro" aria-live="polite">
    <p v-if="brief.intro">{{ brief.intro }}</p>
    <p v-else class="muted writing">
      <span class="spinner" aria-hidden="true"></span>
      L'assistant rédige le résumé du jour… (environ 1 minute)
    </p>
  </section>

  <SurpriseCard />

  <div v-if="brief" class="sections">
    <section v-for="s in brief.sections" :key="s.key" class="card">
      <h3><span aria-hidden="true">{{ s.icon }}</span> {{ s.title }}</h3>
      <p v-if="s.error" class="error">{{ s.error }}</p>
      <ul v-else-if="s.lines.length">
        <li v-for="(line, i) in s.lines" :key="i">{{ line }}</li>
      </ul>
      <p v-else class="muted">{{ s.empty }}</p>
    </section>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import SurpriseCard from '../components/SurpriseCard.vue'
import api, { errorMessage } from '../services/api'

const brief = ref(null)
const loading = ref(false)
const error = ref('')
const writingIntro = ref(false)

const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Bonjour !'
  return hour < 18 ? 'Bon après-midi !' : 'Bonsoir !'
})

function longDate(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })
}

function time(isoDateTime) {
  return isoDateTime.slice(11, 16).replace(':', 'h')
}

async function run(call) {
  loading.value = true
  error.value = ''
  try {
    brief.value = await call()
  } catch (e) {
    error.value = errorMessage(e, "Impossible de joindre l'assistant.")
  } finally {
    loading.value = false
  }
  // L'intro prend environ 1 minute : le brief s'affiche sans l'attendre.
  if (brief.value?.aiEnabled && !brief.value.intro) void writeIntro()
}

// Le brief s'affiche tout de suite ; l'intro (modele local, lent) arrive ensuite.
// Si le modele ne repond pas, le brief reste simplement sans intro.
async function writeIntro() {
  if (writingIntro.value) return
  writingIntro.value = true
  try {
    const withIntro = await api.writeIntro()
    if (brief.value && withIntro.day === brief.value.day) brief.value.intro = withIntro.intro
  } catch {
    // brief deja affiche : rien a signaler
  } finally {
    writingIntro.value = false
  }
}

const regenerate = () => run(api.regenerateBrief)

onMounted(() => run(api.getBrief))
</script>

<style scoped>
.intro {
  margin-bottom: 14px;
  font-size: 18px;
  line-height: 1.5;
  border-left: 4px solid var(--primary);
}
.writing {
  display: flex;
  align-items: center;
  gap: 10px;
}
.sections {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: 14px;
  margin-top: 8px;
}
h3 {
  margin: 0 0 8px;
  font-size: 18px;
}
ul {
  margin: 0;
  padding-left: 20px;
  line-height: 1.6;
}
p {
  margin: 4px 0;
}
</style>
