<template>
  <header class="kid-bar">
    <button v-if="page !== 'home'" type="button" class="home" aria-label="Retour à l'accueil" @click="page = 'home'">🏠</button>
    <h1>{{ title }}</h1>
  </header>

  <main class="kid-main">
    <!-- Accueil : les deux cartes de l'enfant, comme dans l'onglet Apprendre -->
    <div v-if="page === 'home'" class="cards">
      <button type="button" class="card big lecture" @click="page = 'lecture'">
        <span class="emoji" aria-hidden="true">📖</span>
        <strong>Lecture et nombres</strong>
        <span v-if="info?.week.done" class="muted">
          ⭐ {{ info.week.done }} exercice{{ info.week.done > 1 ? 's' : '' }} cette semaine
        </span>
      </button>
      <button type="button" class="card big aventure" @click="page = 'aventure'">
        <span class="emoji" aria-hidden="true">🗺️</span>
        <strong>Aventure</strong>
        <span class="muted">Ton histoire, là où tu l'as laissée.</span>
      </button>
    </div>
    <p v-if="error && page === 'home'" class="error">{{ error }}</p>

    <CaitlynLearning v-else-if="page === 'lecture'" @loaded="info = $event" />
    <ChildAdventure v-else-if="page === 'aventure'" :can-reset="false" />
  </main>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import ChildAdventure from '../components/ChildAdventure.vue'
import api, { errorMessage } from '../services/api'
import CaitlynLearning from './CaitlynLearning.vue'

const page = ref('home')
const info = ref(null)
const error = ref('')
// Le prenom vient du serveur (jamais dans le depot) ; le titre d'installation, du build (VITE_APP_TITLE).
const title = computed(() => (info.value?.name ? `Apprendre - ${info.value.name}` : import.meta.env.VITE_APP_TITLE))

onMounted(async () => {
  try {
    info.value = await api.getChildLearning()
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de joindre l\'assistant pour le moment.')
  }
})
</script>

<style>
/* A part du reste de l'assistant : couleurs douces, grosses cibles tactiles, pas de barre d'onglets. */
body { background: linear-gradient(180deg, #fff1f8 0%, #f5f3ff 100%); min-height: 100vh; }
#app { --accent: #ec4899; }
</style>

<style scoped>
.kid-bar {
  display: flex; align-items: center; gap: 12px; padding: 14px 20px;
  background: #ec4899; color: #fff; box-shadow: 0 2px 10px rgba(236, 72, 153, 0.35);
}
.kid-bar h1 { margin: 0; font-size: 24px; }
.home { min-height: 48px; min-width: 56px; font-size: 24px; background: rgba(255, 255, 255, 0.2); border: none; }
.kid-main { padding: 20px; max-width: 1000px; margin: 0 auto; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 20px; margin-top: 20px; }
.big {
  display: flex; flex-direction: column; align-items: center; gap: 10px; padding: 32px 20px;
  color: var(--text); font-size: 18px; min-height: 220px; justify-content: center;
}
.big strong { font-size: 26px; }
.emoji { font-size: 64px; }
.lecture { border-top: 6px solid #ec4899; }
.aventure { border-top: 6px solid #8b5cf6; }
</style>
