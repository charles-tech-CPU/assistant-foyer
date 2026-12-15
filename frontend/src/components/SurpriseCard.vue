<template>
  <section class="card surprise" aria-live="polite">
    <div class="surprise-head">
      <h3><span aria-hidden="true">🎁</span> Une idée pour le week-end ?</h3>
      <button type="button" :disabled="loading" @click="next">{{ idea ? 'Une autre idée' : 'Surprise-moi !' }}</button>
    </div>
    <p v-if="error" class="error">{{ error }}</p>

    <div v-if="idea" class="idea">
      <img v-if="idea.imageUrl" :src="idea.imageUrl" alt="" class="picture" />
      <span v-else class="picture emoji" aria-hidden="true">{{ idea.icon || '✨' }}</span>
      <div class="text">
        <span class="muted label">{{ idea.label }}</span>
        <strong class="title">{{ idea.title }}</strong>
        <span class="muted">{{ idea.subtitle }}<template v-if="who"> · sur la liste de {{ who }}</template></span>
        <div class="actions">
          <a v-if="idea.link && idea.external" :href="idea.link" target="_blank" rel="noopener" class="link">Voir la recette ↗</a>
          <router-link v-else-if="idea.link" :to="idea.link" class="link">Voir</router-link>
          <button v-if="!picked" type="button" class="secondary" :disabled="loading" @click="pick">C'est parti !</button>
          <span v-else class="ok">✓ Noté, bon week-end !</span>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
// "Surprise-moi" : une idee au hasard (recette, film ou serie a voir, activite) ; un clic en propose une autre.
import { computed, ref } from 'vue'
import { loadPersons, persons } from '../media'
import api, { errorMessage } from '../services/api'

const idea = ref(null)
const picked = ref(false)
const loading = ref(false)
const error = ref('')

const who = computed(() => {
  const names = (idea.value?.personIds ?? [])
    .map(id => persons.value.find(p => p.id === id)?.firstName)
    .filter(Boolean)
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} et ${names.at(-1)}`
})

async function next() {
  loading.value = true
  error.value = ''
  try {
    const [found] = await Promise.all([api.getSurprise(idea.value?.key), loadPersons().catch(() => [])])
    idea.value = found
    picked.value = false
  } catch (e) {
    error.value = errorMessage(e, "Pas d'idée pour le moment, réessaie plus tard.")
  } finally {
    loading.value = false
  }
}

async function pick() {
  try {
    await api.pickSurprise(idea.value.key, idea.value.title)
    picked.value = true
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'enregistrer ce choix.")
  }
}
</script>

<style scoped>
.surprise { margin-bottom: 14px; }
.surprise-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.surprise-head h3 { margin: 0; font-size: 18px; }
.idea { display: flex; gap: 14px; margin-top: 12px; align-items: center; }
.picture { width: 96px; height: 96px; border-radius: 12px; object-fit: cover; flex: 0 0 auto; }
.emoji { display: grid; place-items: center; font-size: 48px; background: var(--surface-2); }
.text { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.label { font-size: 14px; font-weight: 600; }
.title { font-size: 20px; }
.actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 6px; }
.link { font-weight: 600; }
.ok { color: var(--success); font-weight: 600; }
</style>
