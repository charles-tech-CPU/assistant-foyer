<template>
  <div class="page-head">
    <h2><router-link to="/apprendre" class="back" aria-label="Retour à Apprendre">←</router-link> Aventure</h2>
  </div>
  <ChildAdventure />
</template>

<script setup>
// L'aventure dont l'enfant est le heros : sa propre page, a part de la seance du jour.
import ChildAdventure from '../components/ChildAdventure.vue'
</script>

<style scoped>
.back { margin-right: 6px; }
</style>
