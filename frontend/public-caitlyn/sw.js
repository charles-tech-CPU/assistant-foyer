// Service worker minimal : rend l'appli installable (ecran d'accueil de la tablette) sans rien garder en cache,
// pour que la progression vienne toujours du serveur.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()))
self.addEventListener('fetch', () => {})
