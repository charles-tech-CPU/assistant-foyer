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

export const KINDS = [
  { value: 'FILM', label: 'Films' },
  { value: 'SERIE', label: 'Séries' },
  { value: 'JEU', label: 'Jeux vidéo' }
]

const STATUS_LABELS = {
  FILM: { A_VOIR: 'À voir', EN_COURS: 'En cours', VU: 'Vu' },
  SERIE: { A_VOIR: 'À voir', EN_COURS: 'En cours', VU: 'Vue' },
  JEU: { A_VOIR: 'À jouer', EN_COURS: 'En cours', VU: 'Terminé' }
}

export function statusLabel(kind, status) {
  return STATUS_LABELS[kind]?.[status] ?? ''
}

/**
 * Onglets de statut d'un type : a voir, en cours, vu, puis les archives. Pour les series, les archives sont
 * les series terminees (vues ET finies : plus aucun episode a venir) et, a part, les series abandonnees.
 */
export function statusTabs(kind) {
  const tabs = ['A_VOIR', 'EN_COURS', 'VU'].map(value => ({ value, label: statusLabel(kind, value) }))
  if (kind === 'SERIE') {
    return [...tabs, { value: 'ARCHIVES', label: 'Terminées' }, { value: 'ABANDONNEES', label: 'Abandonnées' }]
  }
  return [...tabs, { value: 'ARCHIVES', label: 'Archivés' }]
}

/** Libelle du bouton d'ajout "a voir" selon le type. */
export function wishLabel(kind) {
  return kind === 'JEU' ? 'Envie d’y jouer' : 'Envie de voir'
}

// Textes de "Decouvrir" selon le type (accords : un film vu, une serie vue, un jeu joue).
export const DISCOVER_TEXT = {
  FILM: {
    question: 'Quels films as-tu déjà vus ?',
    yes: 'Vu', no: 'Pas vu',
    item: ['film', 'films'], reviewed: ['passé', 'passés'], done: ['vu', 'vus'],
    empty: 'Plus de film à proposer pour l’instant. Bravo !',
    loading: 'Recherche d’un film…',
    icon: '🎬'
  },
  SERIE: {
    question: 'Quelles séries as-tu déjà vues ?',
    yes: 'Vue', no: 'Pas vue',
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
