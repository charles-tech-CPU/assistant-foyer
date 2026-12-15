<template>
  <button
    v-if="supported"
    type="button"
    class="voice"
    :class="{ listening }"
    :aria-pressed="listening"
    :aria-label="listening ? 'Arrêter l’écoute' : label"
    :title="listening ? 'Arrêter l’écoute' : label"
    :disabled="disabled"
    @click="toggle"
  >
    <span aria-hidden="true">{{ listening ? '⏹' : '🎙️' }}</span>
    <span v-if="showText" class="text">{{ listening ? 'J’écoute…' : 'Dicter' }}</span>
  </button>
  <p v-if="problem" class="error voice-error" role="alert">{{ problem }}</p>
</template>

<script setup>
// Saisie vocale partagee (chat "Discuter", rendez-vous dictes) : reconnaissance vocale du navigateur.
// Emet "interim" pendant qu'on parle, puis "final" avec la phrase reconnue.
import { onBeforeUnmount, ref } from 'vue'
import { canListen, listen } from '../speech'

const props = defineProps({
  label: { type: String, default: 'Parler' },
  lang: { type: String, default: 'fr-FR' },
  disabled: { type: Boolean, default: false },
  showText: { type: Boolean, default: false }
})
const emit = defineEmits(['interim', 'final'])

const supported = canListen()
const listening = ref(false)
const problem = ref('')
let stop = null

const MESSAGES = {
  'not-allowed': 'Micro refusé : autorise-le dans le navigateur pour dicter.',
  'service-not-allowed': 'Micro refusé : autorise-le dans le navigateur pour dicter.',
  'no-speech': 'Je n’ai rien entendu, réessaie.',
  'audio-capture': 'Aucun micro trouvé.',
  network: 'La reconnaissance vocale du navigateur ne répond pas (connexion ?).'
}

function toggle() {
  if (listening.value) {
    stop?.()
    return
  }
  problem.value = ''
  listening.value = true
  stop = listen({
    lang: props.lang,
    onInterim: text => emit('interim', text),
    onFinal: text => emit('final', text),
    onError: code => {
      if (code !== 'aborted') problem.value = MESSAGES[code] ?? 'La dictée n’a pas marché, réessaie.'
    },
    onEnd: () => {
      listening.value = false
      stop = null
    }
  })
}

onBeforeUnmount(() => stop?.())
</script>

<style scoped>
.voice {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-width: 48px;
  background: var(--surface-2);
  color: var(--text);
  border-color: var(--border);
  font-size: 20px;
}
.voice .text {
  font-size: 16px;
}
.voice.listening {
  background: var(--danger);
  border-color: var(--danger);
  color: #fff;
  animation: pulse 1.2s ease-in-out infinite;
}
.voice-error {
  flex-basis: 100%;
  margin: 4px 0 0;
}
@keyframes pulse {
  50% { box-shadow: 0 0 0 8px rgba(214, 69, 69, 0.2); }
}
@media (prefers-reduced-motion: reduce) {
  .voice.listening { animation: none; }
}
</style>
