<template>
  <div class="story">
    <p v-for="(p, i) in paragraphs" :key="i">{{ tidy(p) }}</p>
    <button v-if="canListen" type="button" class="secondary listen" @click="speak(paragraphs.join(' '), 'fr-FR')">🔊 Écouter</button>
  </div>
</template>

<script setup>
// Texte d'une histoire, en grand et aere, que l'enfant peut aussi se faire lire.
import { onBeforeUnmount } from 'vue'
import { canSpeak, speak, stopSpeaking } from '../speech'

defineProps({ paragraphs: { type: Array, required: true } })
const canListen = canSpeak()
// Espaces insecables : un guillemet ou un « ! » ne reste pas seul au bord d'une ligne.
const tidy = text => text.replace(/« /g, '«\u00a0').replace(/ ([»!?:;])/g, '\u00a0$1')
onBeforeUnmount(stopSpeaking)
</script>

<style scoped>
.story { max-width: 680px; font-size: 22px; line-height: 1.7; font-family: 'Comic Sans MS', 'Segoe Print', 'Trebuchet MS', sans-serif; }
.story p { margin: 0 0 12px; }
.listen { min-height: 0; padding: 8px 16px; font-size: 15px; }
</style>
