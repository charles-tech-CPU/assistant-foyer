<template>
  <component :is="to ? 'router-link' : 'div'" :to="to" class="poster-card">
    <div class="poster">
      <img v-if="posterUrl" :src="posterUrl" :alt="`${kind === 'LIVRE' ? 'Couverture' : 'Affiche'} : ${name}`" loading="lazy" />
      <span v-else class="placeholder" aria-hidden="true">{{ PLACEHOLDERS[kind] ?? '🎬' }}</span>
      <span v-if="count" class="count" role="img" :aria-label="countLabel" :title="countLabel">{{ count }}</span>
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
  to: { type: String, default: null },
  // Pastille rouge dans le coin de l'image (rien a 0) et sa description.
  count: { type: Number, default: 0 },
  countLabel: { type: String, default: '' }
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
  position: relative;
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
.count {
  position: absolute;
  top: 8px;
  right: 8px;
  display: grid;
  place-items: center;
  min-width: 38px;
  height: 38px;
  padding: 0 8px;
  border-radius: 999px;
  border: 2px solid #fff;
  background: var(--danger);
  color: #fff;
  font-size: 17px;
  font-weight: 800;
  line-height: 1;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.45);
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
