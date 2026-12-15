<template>
  <section class="card dictate" aria-label="Ajouter un rendez-vous">
    <form class="say" @submit.prevent="understand(sentence)">
      <h3><span aria-hidden="true">🗓️</span> Ajouter un rendez-vous</h3>
      <div class="row">
        <label class="sr-only" for="dictate-text">Rendez-vous</label>
        <input
          id="dictate-text"
          v-model="sentence"
          maxlength="500"
          placeholder="« Rendez-vous dentiste mardi 14h »"
          :disabled="busy"
        />
        <VoiceInput label="Dicter le rendez-vous" show-text :disabled="busy" @interim="sentence = $event" @final="onFinal" />
        <button type="submit" class="secondary" :disabled="busy || !sentence.trim()">Lire</button>
      </div>
    </form>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="done" class="ok" role="status">✓ {{ done }}</p>

    <form v-if="draft" class="preview" @submit.prevent="add">
      <p class="muted">Vérifie avant d'ajouter au calendrier :</p>
      <label class="wide">Titre <input v-model="draft.title" required maxlength="200" /></label>
      <label>Date <input v-model="draft.date" type="date" required /></label>
      <label>Début <input v-model="draft.startTime" type="time" /></label>
      <label>Fin <input v-model="draft.endTime" type="time" :disabled="!draft.startTime" /></label>
      <fieldset v-if="persons.length" class="wide who">
        <legend>Pour qui ?</legend>
        <label v-for="p in persons" :key="p.id" class="chip" :class="{ on: draft.personIds.includes(p.id) }">
          <input v-model="draft.personIds" type="checkbox" :value="p.id" class="sr-only" />
          {{ p.firstName }}
        </label>
      </fieldset>
      <p class="muted wide">{{ draft.startTime ? '' : 'Sans heure : toute la journée.' }}</p>
      <div class="wide actions">
        <button type="submit" :disabled="busy || !draft.title.trim()">{{ busy ? 'Ajout…' : 'Ajouter au calendrier' }}</button>
        <button type="button" class="secondary" @click="draft = null">Annuler</button>
      </div>
    </form>
  </section>
</template>

<script setup>
// Rendez-vous dicte (ou tape) : le serveur lit la phrase, on verifie, puis il part dans calendrier-foyer
// et l'agenda du brief est mis a jour.
import { onMounted, ref } from 'vue'
import { loadPersons, persons } from '../media'
import api, { errorMessage } from '../services/api'
import VoiceInput from './VoiceInput.vue'

const emit = defineEmits(['added'])

const sentence = ref('')
const draft = ref(null)
const busy = ref(false)
const error = ref('')
const done = ref('')

function onFinal(text) {
  sentence.value = text
  void understand(text)
}

async function understand(text) {
  if (!text.trim()) return
  busy.value = true
  error.value = ''
  done.value = ''
  try {
    const parsed = await api.parseEvent(text.trim())
    draft.value = { ...parsed, startTime: parsed.startTime ?? '', endTime: parsed.endTime ?? '' }
  } catch (e) {
    error.value = errorMessage(e, 'Phrase pas comprise, réessaie.')
  } finally {
    busy.value = false
  }
}

async function add() {
  busy.value = true
  error.value = ''
  try {
    const d = draft.value
    await api.addEvent({
      title: d.title.trim(),
      date: d.date,
      startTime: d.startTime || null,
      endTime: d.startTime ? d.endTime || null : null,
      personIds: d.personIds
    })
    const when = new Date(`${d.date}T00:00:00`).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })
    done.value = `« ${d.title.trim()} » ajouté le ${when}${d.startTime ? ` à ${d.startTime.replace(':', 'h')}` : ''}.`
    draft.value = null
    sentence.value = ''
    emit('added')
  } catch (e) {
    error.value = errorMessage(e, "Impossible d'ajouter ce rendez-vous.")
  } finally {
    busy.value = false
  }
}

onMounted(() => loadPersons().catch(() => []))
</script>

<style scoped>
.dictate { margin-bottom: 16px; }
h3 { margin: 0 0 10px; font-size: 18px; }
.row { display: flex; gap: 10px; flex-wrap: wrap; }
.row input { flex: 1 1 240px; }
.preview {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  gap: 10px;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}
.preview label { display: flex; flex-direction: column; gap: 4px; font-weight: 600; }
.preview p { margin: 0; }
.wide { grid-column: 1 / -1; }
.who { border: none; padding: 0; margin: 0; display: flex; flex-wrap: wrap; gap: 8px; }
.who legend { font-weight: 600; margin-bottom: 6px; }
.chip {
  flex-direction: row !important;
  padding: 8px 14px;
  border-radius: 999px;
  border: 1px solid var(--border);
  background: var(--surface-2);
  cursor: pointer;
}
.chip.on { background: var(--primary); border-color: var(--primary); color: var(--on-primary); }
.actions { display: flex; gap: 10px; flex-wrap: wrap; }
.ok { color: var(--success); font-weight: 600; }
</style>
