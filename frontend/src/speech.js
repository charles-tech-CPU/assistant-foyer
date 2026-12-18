// Ecoute d'un mot ou d'une phrase avec la synthese vocale du navigateur (anglais, espagnol...).

export function canSpeak() {
  return typeof window !== 'undefined' && 'speechSynthesis' in window
}

/** Arrete la voix (avant d'ouvrir le micro, pour qu'il n'entende pas l'appareil). */
export function stopSpeaking() {
  if (canSpeak()) window.speechSynthesis.cancel()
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

// ----- Reconnaissance vocale (Web Speech API du navigateur, gratuite, sans service externe a payer) -----

const Recognition = typeof window !== 'undefined' ? (window.SpeechRecognition || window.webkitSpeechRecognition) : null

export function canListen() {
  return Boolean(Recognition)
}

/**
 * Ecoute une phrase : onInterim(texte provisoire) pendant qu'on parle, onFinal(texte, variantes) a la fin,
 * onEnd() quand l'ecoute s'arrete, onError(code) en cas de souci (micro refuse, rien entendu...).
 * Renvoie une fonction pour arreter l'ecoute.
 */
export function listen({ lang = 'fr-FR', alternatives = 1, onInterim, onFinal, onEnd, onError }) {
  const recognition = new Recognition()
  recognition.lang = lang
  recognition.interimResults = true
  recognition.continuous = false
  recognition.maxAlternatives = alternatives
  recognition.onresult = event => {
    let text = ''
    let final = false
    for (const result of event.results) {
      text += result[0].transcript
      final = final || result.isFinal
    }
    if (final) onFinal?.(text.trim(), [text, ...[...event.results].flatMap(r => [...r].map(a => a.transcript))])
    else onInterim?.(text)
  }
  recognition.onerror = event => onError?.(event.error)
  recognition.onend = () => onEnd?.()
  recognition.start()
  return () => recognition.stop()
}
