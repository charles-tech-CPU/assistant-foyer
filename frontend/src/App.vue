<template>
  <header class="topbar">
    <div class="brand">
      <a :href="PORTAL_URL" class="back">← Portail</a>
      <h1><span aria-hidden="true">🏡</span> Assistant</h1>
    </div>
    <nav aria-label="Pages">
      <router-link
        v-for="page in PAGES"
        :key="page.to"
        :to="page.to"
        :class="{ current: isCurrent(page) }"
        :style="{ '--tab': page.color }"
      >
        <span class="tab-icon" aria-hidden="true">{{ page.icon }}</span>
        <span>{{ page.label }}</span>
      </router-link>
    </nav>
  </header>
  <main :style="{ '--accent': accent }">
    <router-view />
  </main>
  <!-- Acces discret a une page hors navigation (volontairement peu visible) -->
  <footer class="corner">
    <router-link to="/emploi" class="quiet" aria-label="Outils" title="Outils">◦</router-link>
  </footer>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { PORTAL_URL } from './portal'

// Onglets : une icone et une couleur chacun ; la couleur de l'onglet ouvert colore aussi la page (--accent).
const PAGES = [
  { to: '/', label: 'Brief du jour', icon: '☀️', color: '#f59e0b', exact: true },
  { to: '/devoirs', label: 'Devoirs', icon: '📚', color: '#10b981' },
  { to: '/a-regarder', label: 'Films, séries, jeux', icon: '🎬', color: '#ef4444' },
  { to: '/livres', label: 'Livres', icon: '📖', color: '#8b5cf6' },
  { to: '/discuter', label: 'Discuter', icon: '💬', color: '#0ea5e9' },
  { to: '/pokemon', label: 'Pokémon', icon: '⚡', color: '#eab308' },
  { to: '/assassins-creed', label: "Assassin's Creed", icon: '🗡️', color: '#b91c1c' },
  { to: '/apprendre', label: 'Apprendre', icon: '🎓', color: '#6366f1' },
  { to: '/progres', label: 'Progrès', icon: '📈', color: '#14b8a6' },
  { to: '/mails', label: 'Mails', icon: '📧', color: '#db2777' }
]

const route = useRoute()
const isCurrent = page => (page.exact ? route.path === page.to : route.path.startsWith(page.to))
const accent = computed(() => PAGES.find(isCurrent)?.color ?? '#64748b')
</script>

<style scoped>
.corner {
  display: flex;
  justify-content: flex-end;
  padding: 0 14px 10px;
  margin-top: auto;
}
.quiet {
  color: var(--text-muted);
  opacity: 0.35;
  font-size: 14px;
  padding: 4px 8px;
}
.quiet:hover,
.quiet:focus-visible {
  opacity: 0.8;
}
</style>
