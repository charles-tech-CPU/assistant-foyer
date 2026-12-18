// « Lis-moi ça » : la reconnaissance vocale du navigateur ecoute l'enfant lire. Comparaison tolerante, a
// l'oreille (« la fee a un fil » ou « la fait un fil »). Un doute n'est jamais une erreur : seul "vrai" sert.
import { ref, watch } from 'vue'
import { canListen } from './speech'

const KEY = 'enfant-lecture-micro'

export const micSupported = canListen()
/** Option choisie par un parent sur cet appareil ; desactivee par defaut. */
export const micEnabled = ref(micSupported && localStorage.getItem(KEY) === 'oui')
watch(micEnabled, on => localStorage.setItem(KEY, on ? 'oui' : 'non'))

const plain = text => text.toLowerCase().replace(/œ/g, 'oe').normalize('NFD').replace(/[\u0300-\u036f]/g, '')

/** Ecriture simplifiee d'un mot, proche de ce qu'on entend : « roue », « roux » et « rou » donnent « rou ». */
function sound(word) {
  return word
    .replace(/eau|au/g, 'o')
    .replace(/ph/g, 'f')
    .replace(/qu|q|c(?![eiyh])/g, 'k')
    .replace(/c(?=[eiy])/g, 's')
    .replace(/ai|ei/g, 'e')
    .replace(/(er|ez|et)$/, 'e')
    .replace(/h(?!$)/g, (h, i, all) => (all[i - 1] === 'c' ? h : ''))
    .replace(/y/g, 'i')
    .replace(/(.)\1+/g, '$1')
    .replace(/(?<=..)[estxdp]+$/, '')
}

const heardAs = text => plain(text).split(/[^a-z0-9]+/).filter(Boolean).map(sound).join('')

function distance(a, b) {
  let previous = Array.from({ length: b.length + 1 }, (_, i) => i)
  for (let i = 1; i <= a.length; i++) {
    const row = [i]
    for (let j = 1; j <= b.length; j++) {
      row.push(Math.min(previous[j] + 1, row[j - 1] + 1, previous[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)))
    }
    previous = row
  }
  return previous[b.length]
}

/** Vrai si une des transcriptions ressemble assez a un des textes attendus (3 lettres sur 4). */
export function soundsRight(expected, transcripts) {
  return expected.filter(Boolean).some(text => {
    const wanted = heardAs(text)
    return transcripts.some(t => {
      const heard = heardAs(t)
      if (!wanted || !heard) return false
      if (/^\d+$/.test(wanted)) return heard === wanted
      return distance(wanted, heard) <= Math.floor(Math.max(wanted.length, heard.length) / 4)
    })
  })
}
