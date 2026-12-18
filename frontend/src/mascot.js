// Ce que dit la mascotte du parcours de l'enfant : toujours bienveillant, jamais « faux » ni « raté ».
const HAPPY = ['Bravo !', 'Super !', 'Tu as réussi !', 'Génial !', 'Oh là là, trop fort !', 'Ma queue brille de joie !']
const CHEER = ['Bien essayé !', 'On y est presque !', 'Pas grave, on apprend ensemble.', 'Merci d’avoir essayé !', 'On la reverra ensemble.']

let previous = ''

/** Une phrase au hasard, differente de la precedente. */
export function mascotSays(success) {
  const choices = (success ? HAPPY : CHEER).filter(t => t !== previous)
  previous = choices[Math.floor(Math.random() * choices.length)]
  return previous
}
