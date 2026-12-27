// Appli de l'enfant (page "Apprendre - <prenom>") : seulement "Lecture et nombres" et "Aventure", sans navigation
// vers le reste de l'assistant. Meme backend et meme base : sa progression est celle de l'onglet Apprendre.
import { createApp } from 'vue'
import CaitlynApp from './CaitlynApp.vue'
import '../style.css'

createApp(CaitlynApp).mount('#app')

// Installable sur la tablette (PWA) : le service worker ne garde rien en cache, il rend l'appli installable.
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}))
}
