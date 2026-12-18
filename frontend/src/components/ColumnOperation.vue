<template>
  <form class="operation" @submit.prevent="submit">
    <div class="columns" role="group" :aria-label="`${a} ${op} ${b}`">
      <span></span><span class="unit">dizaines</span><span class="unit">unités</span>
      <span></span><span>{{ tens(a) }}</span><span>{{ a % 10 }}</span>
      <span class="op">{{ op }}</span><span>{{ tens(b) }}</span><span>{{ b % 10 }}</span>
      <span class="line"></span>
      <span></span>
      <input
        ref="tensField"
        v-model="tensDigit"
        type="text"
        inputmode="numeric"
        maxlength="1"
        autocomplete="off"
        aria-label="Chiffre des dizaines"
        :disabled="disabled"
        @input="tensDigit = digit(tensDigit)"
      />
      <input
        ref="unitsField"
        v-model="unitsDigit"
        type="text"
        inputmode="numeric"
        maxlength="1"
        autocomplete="off"
        aria-label="Chiffre des unités"
        :disabled="disabled"
        @input="onUnits"
      />
    </div>
    <button v-if="!disabled" type="submit" :disabled="unitsDigit === ''">Vérifier</button>
  </form>
</template>

<script setup>
// Une operation posee en colonnes : on remplit les unites, puis les dizaines (vides si le resultat n'en a pas).
import { onMounted, ref } from 'vue'

defineProps({
  a: { type: Number, required: true },
  b: { type: Number, required: true },
  op: { type: String, required: true },
  disabled: { type: Boolean, default: false }
})
const emit = defineEmits(['answer'])

const tensDigit = ref('')
const unitsDigit = ref('')
const tensField = ref(null)
const unitsField = ref(null)

const tens = n => (n >= 10 ? Math.floor(n / 10) : '')
const digit = text => text.replace(/\D/g, '')

function onUnits() {
  unitsDigit.value = digit(unitsDigit.value)
  if (unitsDigit.value) tensField.value?.focus()
}

function submit() {
  if (unitsDigit.value === '') return
  emit('answer', String(Number(`${tensDigit.value}${unitsDigit.value}`)))
}

onMounted(() => unitsField.value?.focus())
</script>

<style scoped>
.operation { display: flex; flex-direction: column; align-items: center; gap: 18px; }
.columns {
  display: grid;
  grid-template-columns: 44px 84px 84px;
  gap: 6px 8px;
  justify-items: center;
  align-items: center;
  font-size: 48px;
  font-weight: 700;
  line-height: 1.1;
  font-family: 'Comic Sans MS', 'Segoe Print', 'Trebuchet MS', sans-serif;
}
.unit { font-size: 14px; font-weight: 600; color: var(--text-muted); font-family: inherit; }
.op { color: var(--accent); }
.line { grid-column: 1 / -1; justify-self: stretch; height: 4px; border-radius: 2px; background: var(--text); }
.columns input { width: 72px; height: 76px; padding: 0; text-align: center; font-size: 44px; font-family: inherit; }
</style>
