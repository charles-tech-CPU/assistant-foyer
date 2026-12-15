<template>
  <section class="card discover" aria-live="polite">
    <div class="head">
      <div>
        <h3>{{ text.question }}</h3>
        <p class="muted">Un titre à la fois, des plus connus aux plus proches de ceux que tu connais. Tu peux t'arrêter quand tu veux.</p>
      </div>
      <button type="button" class="secondary" @click="emit('close')">Arrêter</button>
    </div>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="!item && !loading" class="muted">{{ text.empty }}</p>

    <div v-if="item" class="item" :class="{ busy: loading }">
      <div class="poster">
        <img v-if="item.posterUrl" :src="item.posterUrl" :alt="`Affiche : ${item.name}`" />
        <span v-else aria-hidden="true">{{ text.icon }}</span>
      </div>
      <div class="details">
        <p class="title"><strong>{{ item.name }}</strong> <span class="muted">({{ item.typeLabel }}{{ item.year ? `, ${item.year}` : '' }})</span></p>
        <p v-if="item.reason" class="reason">{{ item.reason }}</p>
        <div class="actions">
          <button type="button" :disabled="loading" @click="answer(true)">{{ text.yes }}</button>
          <button v-if="text.later" type="button" class="secondary" :disabled="loading" @click="answer(false, true)">
            {{ text.later }}
          </button>
          <button type="button" class="secondary" :disabled="loading" @click="answer(false)">{{ text.no }}</button>
        </div>
        <p class="muted small">{{ answered }} {{ plural(text.item, answered) }} {{ plural(text.reviewed, answered) }} en revue, {{ seen }} {{ plural(text.done, seen) }}.</p>
      </div>
    </div>
    <p v-else-if="loading" class="muted"><span class="spinner" aria-hidden="true"></span> {{ text.loading }}</p>
  </section>
</template>

<script setup>
// "Decouvrir" pour un type (FILM, SERIE ou JEU) : meme logique pour les trois, textes de media.js.
import { computed, onMounted, ref, watch } from 'vue'
import { DISCOVER_TEXT } from '../media'
import api, { errorMessage } from '../services/api'

const props = defineProps({
  person: { type: Number, required: true },
  kind: { type: String, required: true }
})
const emit = defineEmits(['close', 'changed'])

const text = computed(() => DISCOVER_TEXT[props.kind])
const item = ref(null)
const answered = ref(0)
const seen = ref(0)
const loading = ref(false)
const error = ref('')

const plural = ([one, many], n) => (n > 1 ? many : one)

async function run(call) {
  loading.value = true
  error.value = ''
  try {
    const step = await call()
    item.value = step.item
    answered.value = step.answered
    seen.value = step.seen
  } catch (e) {
    item.value = null
    error.value = errorMessage(e, 'Impossible de proposer un titre pour le moment.')
  } finally {
    loading.value = false
  }
}

// later : pas vu, mais a garder dans la liste d'envie (jeux : "a jouer plus tard")
async function answer(isSeen, later = false) {
  if (!item.value || loading.value) return
  await run(() => api.answerDiscover(props.person, props.kind, item.value.externalId, isSeen, later, item.value.name))
  if (isSeen || later) emit('changed')
}

const start = () => run(() => api.nextDiscover(props.person, props.kind))
onMounted(start)
watch(() => [props.person, props.kind], start)
</script>

<style scoped>
.discover {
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
.item {
  display: flex;
  gap: 18px;
  margin-top: 14px;
  flex-wrap: wrap;
}
.item.busy {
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
  flex-wrap: wrap;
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
