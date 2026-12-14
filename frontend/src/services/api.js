import axios from 'axios'

// Ports du backend : HTTP en dev (localhost), HTTPS via Tailscale en prod
// (https://serveur-foyer.tail0af124.ts.net) : l'assistant n'est pas expose en HTTP sur le reseau local.
const PORT_BACKEND_HTTP = 8088
const PORT_BACKEND_HTTPS = 8388

// L'API suit le protocole de la page : une page HTTPS qui appelle une API HTTP est
// bloquee par le navigateur ("contenu mixte").
const BASE_URL = window.location.protocol === 'https:'
  ? `https://${window.location.hostname}:${PORT_BACKEND_HTTPS}/api`
  : `http://${window.location.hostname}:${PORT_BACKEND_HTTP}/api`
const client = axios.create({ baseURL: BASE_URL })

const data = r => r.data

export default {
  // Brief du jour (prepare le matin) et nouveau brief a la demande
  getBrief: () => client.get('/brief/today').then(data),
  regenerateBrief: () => client.post('/brief/regenerate').then(data),
  // Intro redigee par le modele local : environ 1 minute sur le serveur
  writeIntro: () => client.post('/brief/today/intro').then(data),

  // Chat : messages du jour, et une question (reponse en ~1 minute)
  getChat: () => client.get('/chat').then(data),
  ask: message => client.post('/chat', { message }).then(data),

  // Devoirs : { subject, description, dueDate }
  getHomework: (includePast = false) => client.get('/homework', { params: { includePast } }).then(data),
  createHomework: payload => client.post('/homework', payload).then(data),
  updateHomework: (id, payload) => client.put(`/homework/${id}`, payload).then(data),
  setHomeworkDone: (id, done) => client.patch(`/homework/${id}`, { done }).then(data),
  deleteHomework: id => client.delete(`/homework/${id}`),

  // Series et films a regarder : { title, kind: 'SERIE' | 'FILM' }
  getWatchlist: () => client.get('/watchlist').then(data),
  createWatchItem: payload => client.post('/watchlist', payload).then(data),
  setWatched: (id, watched) => client.patch(`/watchlist/${id}`, { watched }).then(data),
  deleteWatchItem: id => client.delete(`/watchlist/${id}`)
}

/** Message d'erreur lisible a partir d'une erreur axios. */
export function errorMessage(e, fallback) {
  const detail = e.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}
