<template>
  <div class="page-head">
    <h2>À regarder</h2>
  </div>

  <form class="form-row card" @submit.prevent="add">
    <label class="sr-only" for="watch-title">Titre</label>
    <input id="watch-title" v-model="form.title" placeholder="Titre" maxlength="150" required />
    <label class="sr-only" for="watch-kind">Type</label>
    <select id="watch-kind" v-model="form.kind">
      <option value="SERIE">Série</option>
      <option value="FILM">Film</option>
    </select>
    <button type="submit">Ajouter</button>
  </form>
  <p v-if="error" class="error">{{ error }}</p>

  <ul class="list">
    <li v-for="w in items" :key="w.id" class="card" :class="{ done: w.watched }">
      <input type="checkbox" :checked="w.watched" :aria-label="`Vu : ${w.title}`" @change="toggle(w)" />
      <div class="grow">
        <strong>{{ w.title }}</strong>
        <span class="muted"> · {{ w.kind === 'SERIE' ? 'Série' : 'Film' }}</span>
        <span v-if="w.suggested" class="badge">Suggestion du jour</span>
      </div>
      <button class="danger" :aria-label="`Supprimer ${w.title}`" @click="remove(w)">Supprimer</button>
    </li>
  </ul>
  <p v-if="loaded && !items.length" class="muted">La liste est vide : ajoute une série ou un film.</p>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import api, { errorMessage } from '../services/api'

const items = ref([])
const loaded = ref(false)
const error = ref('')
const form = reactive({ title: '', kind: 'SERIE' })

async function load() {
  items.value = await api.getWatchlist()
  loaded.value = true
}

async function act(call, fallback) {
  error.value = ''
  try {
    await call()
    await load()
  } catch (e) {
    error.value = errorMessage(e, fallback)
  }
}

function add() {
  return act(async () => {
    await api.createWatchItem({ ...form })
    form.title = ''
  }, "Impossible d'ajouter ce titre.")
}

const toggle = w => act(() => api.setWatched(w.id, !w.watched), 'Impossible de mettre à jour ce titre.')
const remove = w => act(() => api.deleteWatchItem(w.id), 'Impossible de supprimer ce titre.')

onMounted(() => act(() => Promise.resolve(), 'Impossible de charger la liste.'))
</script>

<style scoped>
.badge {
  margin-left: 8px;
  font-size: 13px;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
  color: var(--primary);
  background: var(--primary-soft);
}
</style>
