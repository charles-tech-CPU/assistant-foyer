<template>
  <header class="topbar">
    <h1><a :href="PORTAL_URL" class="back">← Portail</a> Assistant</h1>
    <nav aria-label="Pages">
      <router-link to="/">Brief du jour</router-link>
      <router-link to="/devoirs">Devoirs</router-link>
      <router-link to="/a-regarder">Films, séries, jeux</router-link>
      <router-link to="/livres">Livres</router-link>
      <router-link to="/discuter">Discuter</router-link>
      <router-link to="/pokemon">Pokémon</router-link>
      <router-link to="/apprendre">Apprendre</router-link>
      <router-link to="/progres">Progrès</router-link>
    </nav>
  </header>
  <main>
    <router-view />
  </main>
</template>

<script setup>
import { PORTAL_URL } from './portal'
</script>

<style scoped>
.back {
  font-size: 15px;
  font-weight: 600;
  margin-right: 10px;
}
</style>
