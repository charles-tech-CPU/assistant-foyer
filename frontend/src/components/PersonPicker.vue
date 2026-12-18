<template>
  <div class="persons" role="radiogroup" aria-label="Personne">
    <button
      v-for="p in shown"
      :key="p.id"
      type="button"
      role="radio"
      class="person"
      :aria-checked="p.id === personId"
      :class="{ active: p.id === personId }"
      :style="{ '--person': p.color || 'var(--primary)' }"
      @click="personId = p.id"
    >
      {{ p.firstName }}
    </button>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { mediaPersons, personId, persons } from '../media'

// kind (films / series / jeux) : Charles en tete, seul pour les series ; sans kind, tout le foyer.
const props = defineProps({ kind: { type: String, default: null } })
const shown = computed(() => (props.kind ? mediaPersons(props.kind) : persons.value))
</script>

<style scoped>
.persons {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.person {
  background: var(--surface-2);
  color: var(--text);
  border: 2px solid var(--person);
  border-radius: 999px;
  min-height: 44px;
  padding: 8px 16px;
}
.person.active {
  background: var(--person);
  color: var(--on-primary);
}
</style>
