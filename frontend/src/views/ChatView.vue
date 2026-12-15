<template>
  <div class="page-head">
    <div>
      <h2>Discuter</h2>
      <p class="muted">Pose une question sur la journée (agenda, devoirs, résultats…). Le chat repart à zéro chaque matin.</p>
    </div>
  </div>

  <div ref="thread" class="thread" aria-live="polite">
    <p v-if="loaded && !messages.length && !pending" class="muted">Aucun message aujourd'hui.</p>
    <div v-for="m in messages" :key="m.id" class="bubble" :class="m.role">
      <p>{{ m.content }}</p>
      <span class="muted time">{{ time(m.createdAt) }}</span>
    </div>
    <div v-if="pending" class="bubble user">
      <p>{{ pending }}</p>
    </div>
    <div v-if="pending" class="bubble assistant writing">
      <span class="spinner" aria-hidden="true"></span>
      <span class="muted">L'assistant réfléchit… (environ 1 minute)</span>
    </div>
  </div>

  <p v-if="error" class="error">{{ error }}</p>

  <form class="form-row card" @submit.prevent="send">
    <label class="sr-only" for="chat-message">Ta question</label>
    <textarea
      id="chat-message"
      v-model="draft"
      rows="2"
      maxlength="2000"
      placeholder="Ta question…"
      :disabled="!!pending"
      @keydown.enter.exact.prevent="send"
    ></textarea>
    <button type="submit" :disabled="!!pending || !draft.trim()">Envoyer</button>
  </form>
</template>

<script setup>
import { nextTick, onMounted, ref } from 'vue'
import api, { errorMessage } from '../services/api'

const messages = ref([])
const loaded = ref(false)
const draft = ref('')
// Question en attente de reponse (affichee tout de suite, enregistree avec la reponse)
const pending = ref('')
const error = ref('')
const thread = ref(null)

function time(isoDateTime) {
  return isoDateTime.slice(11, 16).replace(':', 'h')
}

async function scrollDown() {
  await nextTick()
  thread.value?.lastElementChild?.scrollIntoView({ behavior: 'smooth', block: 'end' })
}

async function send() {
  const question = draft.value.trim()
  if (!question || pending.value) return
  pending.value = question
  draft.value = ''
  error.value = ''
  await scrollDown()
  try {
    const { question: asked, reply } = await api.ask(question)
    messages.value.push(asked, reply)
  } catch (e) {
    draft.value = question // pour pouvoir renvoyer la question
    error.value = errorMessage(e, "Impossible de joindre l'assistant.")
  } finally {
    pending.value = ''
    await scrollDown()
  }
}

onMounted(async () => {
  try {
    messages.value = await api.getChat()
  } catch (e) {
    error.value = errorMessage(e, "Impossible de joindre l'assistant.")
  } finally {
    loaded.value = true
    await scrollDown()
  }
})
</script>

<style scoped>
.thread {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin: 8px 0 14px;
}
.bubble {
  max-width: 85%;
  padding: 12px 16px;
  border-radius: 16px;
  background: var(--surface);
  border: 1px solid var(--border);
  box-shadow: var(--shadow);
}
.bubble p {
  margin: 0;
  white-space: pre-wrap;
  line-height: 1.5;
}
.bubble.user {
  align-self: flex-end;
  background: var(--primary-soft);
}
.bubble.assistant {
  align-self: flex-start;
}
.writing {
  display: flex;
  align-items: center;
  gap: 10px;
}
.time {
  display: block;
  margin-top: 4px;
  font-size: 13px;
}
textarea {
  flex: 1;
  resize: vertical;
}
</style>
