<template>
  <section class="card onboarding" aria-live="polite">
    <div class="head">
      <div>
        <h3>Quels films as-tu déjà vus ?</h3>
        <p class="muted">Un film à la fois, des plus connus aux plus proches de ceux que tu as vus. Tu peux t'arrêter quand tu veux.</p>
      </div>
      <button type="button" class="secondary" @click="emit('close')">Arrêter</button>
    </div>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="!film && !loading" class="muted">Plus de film à proposer pour l'instant. Bravo !</p>

    <div v-if="film" class="film" :class="{ busy: loading }">
      <div class="poster">
        <img v-if="film.posterUrl" :src="film.posterUrl" :alt="`Affiche : ${film.name}`" />
        <span v-else aria-hidden="true">🎬</span>
      </div>
      <div class="details">
        <p class="title"><strong>{{ film.name }}</strong> <span class="muted">({{ film.typeLabel }}{{ film.year ? `, ${film.year}` : '' }})</span></p>
        <p v-if="film.reason" class="reason">{{ film.reason }}</p>
        <div class="actions">
          <button type="button" :disabled="loading" @click="answer(true)">Vu</button>
          <button type="button" class="secondary" :disabled="loading" @click="answer(false)">Pas vu</button>
        </div>
        <p class="muted small">{{ answered }} film{{ answered > 1 ? 's' : '' }} passé{{ answered > 1 ? 's' : '' }} en revue, {{ seen }} vu{{ seen > 1 ? 's' : '' }}.</p>
      </div>
    </div>
    <p v-else-if="loading" class="muted"><span class="spinner" aria-hidden="true"></span> Recherche d'un film…</p>
  </section>
</template>

<script setup>
import { onMounted, ref, watch } from 'vue'
import api, { errorMessage } from '../services/api'

const props = defineProps({ person: { type: Number, required: true } })
const emit = defineEmits(['close', 'changed'])

const film = ref(null)
const answered = ref(0)
const seen = ref(0)
const loading = ref(false)
const error = ref('')

async function run(call) {
  loading.value = true
  error.value = ''
  try {
    const step = await call()
    film.value = step.film
    answered.value = step.answered
    seen.value = step.seen
  } catch (e) {
    error.value = errorMessage(e, 'Impossible de proposer un film pour le moment.')
  } finally {
    loading.value = false
  }
}

async function answer(isSeen) {
  if (!film.value || loading.value) return
  await run(() => api.answerFilm(props.person, film.value.externalId, isSeen))
  if (isSeen) emit('changed')
}

onMounted(() => run(() => api.nextFilm(props.person)))
watch(() => props.person, () => run(() => api.nextFilm(props.person)))
</script>

<style scoped>
.onboarding {
  margin-bottom: 16px;
  border-left: 4px solid var(--primary);
}
.head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}
h3 {
  margin: 0 0 4px;
}
.film {
  display: flex;
  gap: 18px;
  margin-top: 14px;
  flex-wrap: wrap;
}
.film.busy {
  opacity: 0.6;
}
.poster {
  width: 180px;
  aspect-ratio: 2 / 3;
  border-radius: 12px;
  overflow: hidden;
  background: var(--surface-2);
  display: grid;
  place-items: center;
  font-size: 48px;
  flex-shrink: 0;
}
.poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.details {
  flex: 1;
  min-width: 220px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.title {
  font-size: 20px;
  margin: 0;
}
.reason {
  margin: 0;
  color: var(--primary);
  font-weight: 600;
}
.actions {
  display: flex;
  gap: 10px;
}
.actions button {
  flex: 1;
  max-width: 160px;
}
.small {
  font-size: 14px;
  margin: 0;
}
</style>
