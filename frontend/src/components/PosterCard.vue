<template>
  <component :is="to ? 'router-link' : 'div'" :to="to" class="poster-card">
    <div class="poster">
      <img v-if="posterUrl" :src="posterUrl" :alt="`${kind === 'LIVRE' ? 'Couverture' : 'Affiche'} : ${name}`" loading="lazy" />
      <span v-else class="placeholder" aria-hidden="true">{{ PLACEHOLDERS[kind] ?? '🎬' }}</span>
    </div>
    <div class="info">
      <strong>{{ name }}</strong>
      <span class="muted small">{{ subtitle }}</span>
      <slot />
    </div>
  </component>
</template>

<script setup>
import { computed } from 'vue'

defineOptions({ inheritAttrs: false })

const PLACEHOLDERS = { JEU: '🎮', LIVRE: '📖' }

const props = defineProps({
  name: { type: String, required: true },
  kind: { type: String, required: true },
  posterUrl: { type: String, default: null },
  year: { type: [Number, String], default: null },
  typeLabel: { type: String, default: '' },
  to: { type: String, default: null }
})

const subtitle = computed(() => [props.typeLabel, props.year].filter(Boolean).join(' · '))
</script>

<style scoped>
.poster-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  color: var(--text);
  min-width: 0;
}
.poster {
  aspect-ratio: 2 / 3;
  border-radius: 12px;
  overflow: hidden;
  background: var(--surface-2);
  border: 1px solid var(--border);
  display: grid;
  place-items: center;
}
.poster img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.placeholder {
  font-size: 40px;
}
.info {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.small {
  font-size: 14px;
}
</style>
