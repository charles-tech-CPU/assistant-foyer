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

/** Onglets de statut d'un type : a voir, en cours, vu, et les archives. */
export function statusTabs(kind) {
  return [
    ...['A_VOIR', 'EN_COURS', 'VU'].map(value => ({ value, label: statusLabel(kind, value) })),
    { value: 'ARCHIVES', label: 'Archivés' }
  ]
}

/** Libelle du bouton d'ajout "a voir" selon le type. */
export function wishLabel(kind) {
  return kind === 'JEU' ? 'Envie d’y jouer' : 'Envie de voir'
}
