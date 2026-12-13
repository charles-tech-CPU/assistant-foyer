<template>
  <div class="page-head">
    <h2>Devoirs</h2>
    <label class="past">
      <input v-model="includePast" type="checkbox" @change="load" /> Voir les anciens
    </label>
  </div>

  <form class="form-row card" @submit.prevent="add">
    <label class="sr-only" for="hw-subject">Matière</label>
    <input id="hw-subject" v-model="form.subject" list="subjects" placeholder="Matière" maxlength="60" required />
    <datalist id="subjects">
      <option v-for="s in SUBJECTS" :key="s" :value="s" />
    </datalist>
    <label class="sr-only" for="hw-description">Description</label>
    <input id="hw-description" v-model="form.description" placeholder="Ce qu'il faut faire" maxlength="2000" required />
    <label class="sr-only" for="hw-due">À rendre le</label>
    <input id="hw-due" v-model="form.dueDate" type="date" required />
    <button type="submit">Ajouter</button>
  </form>
  <p v-if="error" class="error">{{ error }}</p>

  <template v-for="group in groups" :key="group.date">
    <h3 :class="{ late: group.late }">{{ group.label }}</h3>
    <ul class="list">
      <li v-for="h in group.items" :key="h.id" class="card" :class="{ done: h.done }">
        <input type="checkbox" :checked="h.done" :aria-label="`Fait : ${h.subject}`" @change="toggle(h)" />
        <div class="grow">
          <strong>{{ h.subject }}</strong> — {{ h.description }}
        </div>
        <button class="danger" :aria-label="`Supprimer ${h.subject}`" @click="remove(h)">Supprimer</button>
      </li>
    </ul>
  </template>
  <p v-if="loaded && !items.length" class="muted">Aucun devoir à venir.</p>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import api, { errorMessage } from '../services/api'

const SUBJECTS = ['Français', 'Maths', 'Anglais', 'Histoire-Géo', 'Sciences', 'Espagnol', 'Musique', 'Arts plastiques']

const items = ref([])
const loaded = ref(false)
const includePast = ref(false)
const error = ref('')

function iso(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

function tomorrow() {
  const d = new Date()
  d.setDate(d.getDate() + 1)
  return iso(d)
}

// Saisie du soir : a rendre demain par defaut
const form = reactive({ subject: '', description: '', dueDate: tomorrow() })

function dayLabel(date) {
  const today = iso(new Date())
  if (date === today) return "Pour aujourd'hui"
  if (date === tomorrow()) return 'Pour demain'
  const label = new Date(`${date}T00:00:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })
  return date < today ? `${label} (passé)` : `Pour ${label}`
}

const groups = computed(() => {
  const byDate = new Map()
  for (const h of items.value) {
    if (!byDate.has(h.dueDate)) byDate.set(h.dueDate, [])
    byDate.get(h.dueDate).push(h)
  }
  const today = iso(new Date())
  return [...byDate.entries()].map(([date, list]) => ({
    date,
    label: dayLabel(date),
    late: date < today && list.some(h => !h.done),
    items: list
  }))
})

async function load() {
  items.value = await api.getHomework(includePast.value)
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
    await api.createHomework({ ...form })
    form.description = ''
  }, "Impossible d'ajouter le devoir.")
}

const toggle = h => act(() => api.setHomeworkDone(h.id, !h.done), 'Impossible de mettre à jour le devoir.')
const remove = h => act(() => api.deleteHomework(h.id), 'Impossible de supprimer le devoir.')

onMounted(() => act(() => Promise.resolve(), 'Impossible de charger les devoirs.'))
</script>

<style scoped>
h3 {
  margin: 18px 0 8px;
  text-transform: capitalize;
}
h3.late {
  color: var(--danger);
}
.past {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--text-muted);
}
</style>
