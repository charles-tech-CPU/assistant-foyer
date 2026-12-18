<template>
  <div class="runner">
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="loaded && !error && !series.length" class="muted">Pas encore d'exercice : ajoute d'abord un son dans l'onglet « Sons ».</p>

    <!-- Fin de serie -->
    <section v-if="finished" class="card end" aria-live="polite">
      <p class="big">🌟</p>
      <p class="score">{{ score }} / {{ series.length }}</p>
      <p class="muted">{{ score === series.length ? 'Tout est juste, bravo !' : 'Bien travaillé ! Ce qui a été difficile reviendra plus souvent.' }}</p>
      <button type="button" @click="load">Encore une série</button>
    </section>

    <!-- Exercice en cours -->
    <section v-else-if="current" class="card exercise">
      <div class="steps" aria-hidden="true">
        <span v-for="(e, i) in series" :key="i" :class="{ done: i < index, now: i === index }"></span>
      </div>
      <ChildExercise
        :key="`${round}-${index}`"
        :exercise="current"
        :last="index + 1 === series.length"
        @answered="onAnswered"
        @next="index += 1"
      />
    </section>
  </div>
</template>

<script setup>
// Entrainement libre : une serie de 10 exercices d'une matiere, un a la fois.
import { computed, onMounted, ref } from 'vue'
import ChildExercise from './ChildExercise.vue'
import api, { errorMessage } from '../services/api'

const props = defineProps({ subject: { type: String, required: true } })
const emit = defineEmits(['answered'])

const series = ref([])
const index = ref(0)
const round = ref(0)
const score = ref(0)
const loaded = ref(false)
const error = ref('')

const current = computed(() => series.value[index.value])
const finished = computed(() => loaded.value && series.value.length > 0 && index.value >= series.value.length)

function onAnswered(result) {
  if (result.correct) score.value += 1
  emit('answered')
}

async function load() {
  error.value = ''
  loaded.value = false
  try {
    series.value = await api.getChildExercises(props.subject)
    index.value = 0
    score.value = 0
    round.value += 1
  } catch (e) {
    series.value = []
    error.value = errorMessage(e, 'Impossible de préparer les exercices.')
  } finally {
    loaded.value = true
  }
}

onMounted(load)
</script>

<style scoped>
.exercise { display: flex; flex-direction: column; align-items: center; gap: 14px; padding: 24px 18px; }
.steps { display: flex; gap: 6px; }
.steps span { width: 22px; height: 8px; border-radius: 999px; background: var(--surface-2); border: 1px solid var(--border); }
.steps span.done { background: var(--accent); border-color: var(--accent); }
.steps span.now { background: color-mix(in srgb, var(--accent) 40%, white); }
.end { text-align: center; }
.big { font-size: 56px; margin: 0; }
.score { font-size: 32px; font-weight: 800; margin: 4px 0; }
</style>
