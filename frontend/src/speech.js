// Ecoute d'un mot ou d'une phrase avec la synthese vocale du navigateur (anglais, espagnol...).

export function canSpeak() {
  return typeof window !== 'undefined' && 'speechSynthesis' in window
}

/** Lit le texte dans la langue donnee (ex. 'en-GB'), un peu plus lentement que la normale. */
export function speak(text, lang) {
  if (!canSpeak() || !lang) return
  window.speechSynthesis.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = lang
  utterance.rate = 0.85
  const prefix = lang.split('-')[0]
  const voice = window.speechSynthesis.getVoices().find(v => v.lang?.startsWith(prefix))
  if (voice) utterance.voice = voice
  window.speechSynthesis.speak(utterance)
}
