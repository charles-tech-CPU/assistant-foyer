<template>
  <form class="correction-form" @submit.prevent="save">
    <p class="muted small">
      Fais dire la phrase par une personne qui parle {{ language }}, écoute-la, puis corrige les textes si besoin.
    </p>

    <!-- Enregistrement (MediaRecorder du navigateur) -->
    <div class="record">
      <p v-if="!supported" class="error small">Ce navigateur ne permet pas d'enregistrer le son.</p>
      <template v-else>
        <button v-if="!recording" type="button" class="secondary" :disabled="saving" @click="start">
          🎙️ {{ audio ? 'Réenregistrer' : 'Enregistrer' }}
        </button>
        <button v-else type="button" class="danger" @click="stop">⏹ Arrêter ({{ seconds }} s)</button>
        <audio v-if="previewUrl" :src="previewUrl" controls class="preview"></audio>
        <span v-else-if="item.hasAudio && !recording" class="muted small">Un enregistrement existe déjà (gardé si tu n'en refais pas).</span>
      </template>
    </div>
    <p v-if="micError" class="error small">{{ micError }}</p>

    <label :for="`fr-${uid}`">Français corrigé <span class="muted small">(facultatif)</span></label>
    <input :id="`fr-${uid}`" v-model="fr" maxlength="200" :placeholder="item.fr" autocomplete="off" />
    <label :for="`target-${uid}`">{{ languageLabel }} corrigé <span class="muted small">(facultatif)</span></label>
    <input :id="`target-${uid}`" v-model="target" maxlength="200" :placeholder="item.target.join(' / ')" autocomplete="off" spellcheck="false" />

    <div class="form-actions">
      <button type="submit" :disabled="saving || recording || (!audio && !item.hasAudio)">
        {{ saving ? 'Enregistrement…' : 'Enregistrer la correction' }}
      </button>
      <button type="button" class="secondary" :disabled="saving" @click="emit('cancel')">Annuler</button>
      <span v-if="!audio && !item.hasAudio" class="muted small">Enregistre d'abord la phrase prononcée.</span>
    </div>
  </form>
</template>

<script setup>
// Correction d'une phrase par une locutrice native : enregistrement audio (MediaRecorder) et textes corriges.
import { computed, onBeforeUnmount, ref } from 'vue'

const props = defineProps({
  item: { type: Object, required: true },
  languageLabel: { type: String, required: true },
  saving: { type: Boolean, default: false }
})
const emit = defineEmits(['save', 'cancel'])

const uid = props.item.key.replace(/[^a-z0-9]/gi, '-')
const language = computed(() => props.languageLabel.toLowerCase())
const supported = typeof window.MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

const fr = ref('')
const target = ref('')
const audio = ref(null)
const previewUrl = ref('')
const recording = ref(false)
const seconds = ref(0)
const micError = ref('')
let recorder = null
let stream = null
let timer = null

async function start() {
  micError.value = ''
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true })
  } catch {
    micError.value = "Micro inaccessible : autorise-le dans le navigateur (la page doit être en HTTPS)."
    return
  }
  const chunks = []
  recorder = new MediaRecorder(stream)
  recorder.ondataavailable = e => { if (e.data.size) chunks.push(e.data) }
  recorder.onstop = () => {
    // Type sans les codecs (« audio/webm;codecs=opus » -> « audio/webm ») : c'est celui que garde le serveur.
    const type = (recorder.mimeType || chunks[0]?.type || 'audio/webm').split(';')[0]
    audio.value = new Blob(chunks, { type })
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = URL.createObjectURL(audio.value)
    release()
  }
  recorder.start()
  recording.value = true
  seconds.value = 0
  timer = setInterval(() => { seconds.value += 1 }, 1000)
}

function stop() {
  recorder?.stop()
  recording.value = false
  clearInterval(timer)
}

function release() {
  stream?.getTracks().forEach(t => t.stop())
  stream = null
}

function save() {
  emit('save', { audio: audio.value, fr: fr.value.trim(), target: target.value.trim() })
}

onBeforeUnmount(() => {
  clearInterval(timer)
  if (recorder?.state === 'recording') recorder.stop()
  release()
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
})
</script>

<style scoped>
.correction-form { display: flex; flex-direction: column; gap: 8px; padding: 10px 0 4px; }
.correction-form p { margin: 0; }
.correction-form label { font-weight: 600; font-size: 14px; }
.record { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.preview { height: 40px; max-width: 100%; }
.form-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 4px; }
.small { font-size: 14px; }
</style>
