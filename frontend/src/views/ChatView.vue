<template>
  <div class="page-head">
    <div>
      <h2>Discuter</h2>
      <p class="muted">
        Pose une question sur la journée (agenda, devoirs, résultats…), ou demande de la musique
        (« mets du Stromae », « trouve l'album Racine carrée »). Le chat repart à zéro chaque matin.
      </p>
    </div>
  </div>

  <div ref="thread" class="thread" aria-live="polite">
    <p v-if="loaded && !messages.length && !pending" class="muted">Aucun message aujourd'hui.</p>
    <div v-for="m in messages" :key="m.id" class="bubble" :class="m.role">
      <p>{{ m.content }}</p>
      <ul v-if="m.music?.length" class="music">
        <li v-for="r in m.music" :key="r.url">
          <a :href="r.url" target="_blank" rel="noopener" class="music-card">
            <img v-if="r.imageUrl" :src="r.imageUrl" :alt="`Pochette : ${r.name}`" :class="r.kind" />
            <span v-else class="cover" :class="r.kind" aria-hidden="true">♪</span>
            <span class="music-text">
              <strong>{{ r.name }}</strong>
              <span class="muted">{{ r.details }}</span>
              <span class="open">Ouvrir dans Spotify ↗</span>
            </span>
          </a>
        </li>
      </ul>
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
    <VoiceInput label="Poser la question à l’oral" :disabled="!!pending" @interim="draft = $event" @final="onSpoken" />
    <button type="submit" :disabled="!!pending || !draft.trim()">Envoyer</button>
  </form>
</template>

<script setup>
import { nextTick, onMounted, ref } from 'vue'
import VoiceInput from '../components/VoiceInput.vue'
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

// Question dictee : envoyee des qu'elle est reconnue, comme une question tapee puis "Entree".
function onSpoken(text) {
  draft.value = text
  void send()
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
/* Resultats Spotify : le lien open.spotify.com ouvre l'appli si elle est installee, sinon le lecteur web. */
.music {
  list-style: none;
  margin: 10px 0 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.music-card {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--surface-2);
  color: var(--text);
}
.music-card:hover {
  border-color: var(--primary);
}
.music-card img,
.music-card .cover {
  width: 64px;
  height: 64px;
  border-radius: 8px;
  object-fit: cover;
  flex-shrink: 0;
}
.music-card .artist {
  border-radius: 50%;
}
.music-card .cover {
  display: grid;
  place-items: center;
  font-size: 28px;
  background: var(--surface);
}
.music-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.music-text .muted {
  font-size: 14px;
}
.open {
  font-size: 14px;
  font-weight: 600;
  color: #117a3d;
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
