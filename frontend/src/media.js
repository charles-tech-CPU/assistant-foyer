import { ref, watch } from 'vue'
import api from './services/api'

// Personne du foyer dont on affiche les listes : chacun a ses statuts, choix garde sur l'appareil.
export const persons = ref([])
export const personId = ref(Number(localStorage.getItem('media-person')) || null)

watch(personId, id => {
  if (id) localStorage.setItem('media-person', String(id))
})

let loading = null

/** Charge les personnes (une fois) et choisit la premiere si aucune ne l'est encore. */
export function loadPersons() {
  loading ??= api.getPersons().then(list => {
    persons.value = list
    if (!list.some(p => p.id === personId.value)) personId.value = list[0]?.id ?? null
    return list
  }).catch(e => {
    loading = null
    throw e
  })
  return loading
}

// Films et series : Charles d'abord, et seul profil propose pour les series (les statuts des autres
// restent en base, ils ne sont simplement plus affiches).
const isCharles = p => p.firstName.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase() === 'charles'

/** Personnes proposees pour un type : Charles en tete ; series : Charles seul (s'il existe). */
export function mediaPersons(kind) {
  const charles = persons.value.filter(isCharles)
  if (kind === 'SERIE' && charles.length) return charles
  return [...charles, ...persons.value.filter(p => !isCharles(p))]
}

/** Selectionne Charles (ouverture du gestionnaire films/series). */
export function selectCharles() {
  const charles = persons.value.find(isCharles)
  if (charles) personId.value = charles.id
}

/** Series : bascule sur Charles si la personne choisie n'est pas proposee pour ce type. */
export function ensureMediaPerson(kind) {
  const allowed = mediaPersons(kind)
  if (allowed.length && !allowed.some(p => p.id === personId.value)) personId.value = allowed[0].id
}

export const KINDS = [
  { value: 'FILM', label: 'Films' },
  { value: 'SERIE', label: 'Séries' },
  { value: 'JEU', label: 'Jeux vidéo' }
]

const STATUS_LABELS = {
  FILM: { A_VOIR: 'À voir', EN_COURS: 'En cours', VU: 'Vu' },
  SERIE: { A_VOIR: 'À voir', EN_COURS: 'En cours', VU: 'Vue', TERMINE: 'Terminée' },
  JEU: { A_VOIR: 'À jouer', EN_COURS: 'En cours', VU: 'Terminé' }
}

export function statusLabel(kind, status) {
  return STATUS_LABELS[kind]?.[status] ?? ''
}

/**
 * Onglets de statut d'un type. Series : a voir, en cours, vue (tout vu, suite annoncee), terminee (tout vu,
 * rien d'annonce) : ces quatre etats sont calcules par le serveur ; puis abandonnees, le seul choisi a la main.
 * Films et jeux : a voir, en cours, vu, archives.
 */
export function statusTabs(kind) {
  if (kind === 'SERIE') {
    return [...['A_VOIR', 'EN_COURS', 'VU', 'TERMINE'].map(value => ({ value, label: statusLabel(kind, value) })),
      { value: 'ABANDONNEES', label: 'Abandonnées' }]
  }
  const tabs = ['A_VOIR', 'EN_COURS', 'VU'].map(value => ({ value, label: statusLabel(kind, value) }))
  return [...tabs, { value: 'ARCHIVES', label: 'Archivés' }]
}

/** Ce que veut dire l'etat calcule d'une serie. */
export const SERIES_STATE_HELP = {
  A_VOIR: 'Aucun épisode vu.',
  EN_COURS: 'Des épisodes déjà sortis restent à voir.',
  VU: 'À jour : tous les épisodes sortis sont vus, la suite est annoncée.',
  TERMINE: 'Tous les épisodes sont vus et aucun nouvel épisode n’est annoncé.'
}

/** Libelle du bouton d'ajout "a voir" selon le type. */
export function wishLabel(kind) {
  return kind === 'JEU' ? 'Envie d’y jouer' : 'Envie de voir'
}

// Textes de "Decouvrir" selon le type (accords : un film vu, une serie vue, un jeu joue).
export const DISCOVER_TEXT = {
  FILM: {
    question: 'Quels films as-tu déjà vus ?',
    yes: 'Vu', no: 'Pas vu', later: 'À voir',
    item: ['film', 'films'], reviewed: ['passé', 'passés'], done: ['vu', 'vus'],
    empty: 'Plus de film à proposer pour l’instant. Bravo !',
    loading: 'Recherche d’un film…',
    icon: '🎬'
  },
  SERIE: {
    question: 'Quelles séries as-tu déjà vues ?',
    yes: 'Vue', no: 'Pas vue', later: 'À voir',
    item: ['série', 'séries'], reviewed: ['passée', 'passées'], done: ['vue', 'vues'],
    empty: 'Plus de série à proposer pour l’instant. Bravo !',
    loading: 'Recherche d’une série…',
    icon: '📺'
  },
  JEU: {
    question: 'À quels jeux as-tu déjà joué ?',
    yes: 'Joué', no: 'Pas joué', later: 'À jouer plus tard',
    item: ['jeu', 'jeux'], reviewed: ['passé', 'passés'], done: ['joué', 'joués'],
    empty: 'Plus de jeu à proposer pour l’instant. Bravo !',
    loading: 'Recherche d’un jeu…',
    icon: '🎮'
  }
}
