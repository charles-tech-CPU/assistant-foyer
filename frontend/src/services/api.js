import axios from 'axios'

// Ports du backend : HTTP en dev (localhost), HTTPS via Tailscale en prod
// (https://serveur-foyer.tail0af124.ts.net) : l'assistant n'est pas expose en HTTP sur le reseau local.
const PORT_BACKEND_HTTP = 8088
const PORT_BACKEND_HTTPS = 8388

// L'API suit le protocole de la page : une page HTTPS qui appelle une API HTTP est
// bloquee par le navigateur ("contenu mixte").
// L'appli de l'enfant (page Caitlyn) passe par son propre serveur, qui ne relaie que ses routes : VITE_API_BASE=/api.
const BASE_URL = import.meta.env.VITE_API_BASE || (window.location.protocol === 'https:'
  ? `https://${window.location.hostname}:${PORT_BACKEND_HTTPS}/api`
  : `http://${window.location.hostname}:${PORT_BACKEND_HTTP}/api`)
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

  // Series, films et jeux video : kind = 'FILM' | 'SERIE' | 'JEU',
  // status = 'A_VOIR' | 'EN_COURS' | 'VU' (statut propre a chaque personne). Series : etat calcule
  // ('A_VOIR' | 'EN_COURS' | 'VU' | 'TERMINE') ; setStatus n'accepte que 'A_VOIR' (ajouter), 'VU' (tout cocher), null.
  getPersons: () => client.get('/media/persons').then(data),
  getTitles: (person, kind, status) => client.get('/media/titles', { params: { person, kind, status } }).then(data),
  // Reste a voir (FILM ou SERIE) : { total, titles, byYear: [{ year, count, titles }] } (episodes ou films)
  // Episodes a voir des series "EN_COURS" ou "VU", par date : { items, total, page, pages, undated }
  getEpisodesToWatch: (person, status, page) => client.get('/media/episodes', { params: { person, status, page } }).then(data),
  getRemaining: (person, kind) => client.get('/media/remaining', { params: { person, kind } }).then(data),
  searchTitles: (person, kind, q) => client.get('/media/search', { params: { person, kind, q } }).then(data),
  addTitle: (person, kind, externalId, status) =>
    client.post('/media/titles', { person, kind, externalId, status }).then(data),
  getTitle: (id, person) => client.get(`/media/titles/${id}`, { params: { person } }).then(data),
  setStatus: (id, person, status) => client.put(`/media/titles/${id}/status`, { person, status }).then(data),
  // Series : abandonner (onglet Abandonnees) ou reprendre (l'etat calcule revient)
  setAbandoned: (id, person, abandoned) =>
    client.put(`/media/titles/${id}/abandon`, { person, abandoned }).then(data),
  // Ajoute un titre propose (brief...) a la liste "a voir", sans toucher un titre deja dans la liste
  addToWishlist: (person, kind, externalId) =>
    client.post('/media/wishlist', { person, kind, externalId }).then(data),
  setReview: (id, person, review) => client.put(`/media/titles/${id}/review`, { person, ...review }).then(data),
  // Relit les fiches TMDB/IGDB tout de suite (sinon chaque matin a 5h) : un type, ou une fiche
  refreshTitles: kind => client.post('/media/refresh', null, { params: { kind } }).then(data),
  refreshTitle: (id, person) => client.post(`/media/titles/${id}/refresh`, null, { params: { person } }).then(data),
  // episode null = toute la saison
  setEpisodes: (id, person, season, episode, seen) =>
    client.put(`/media/titles/${id}/episodes`, { person, season, episode, seen }).then(data),
  // Decouvrir (un titre a la fois, vu / pas vu) : { item, answered, seen }
  nextDiscover: (person, kind) => client.get('/media/discover/next', { params: { person, kind } }).then(data),
  // later = pas vu, mais garde dans la liste "a voir" / "a jouer" ; name : pour varier les sagas proposees
  answerDiscover: (person, kind, externalId, seen, later = false, name = null) =>
    client.post('/media/discover', { person, kind, externalId, seen, later, name }).then(data),

  // Quiz Pokemon (Pokedex local, parties cote serveur : la reponse n'arrive qu'en fin de partie)
  // Assassin's Creed : epoques, jeux (checklist, carte), progression commune au foyer
  getAssassins: () => client.get('/assassins').then(data),
  getAssassinsFresque: () => client.get('/assassins/fresque').then(data),
  // key = "<id du jeu>/<id de l'element>" ; renvoie le catalogue a jour
  setAssassinsCounter: body => client.put('/assassins/counter', body).then(data),
  setAssassinsProgress: (key, done) => client.put('/assassins/progress', { key, done }).then(data),

  getPokedexStatus: () => client.get('/pokemon/status').then(data),
  // { detailed : niveaux importes ou non, pokemon : une ligne par Pokemon }
  getPokedexTable: () => client.get('/pokemon/pokedex').then(data),
  getPokemonModes: () => client.get('/pokemon/modes').then(data),
  // Classement par points de tout le foyer (mode null = tous les modes)
  getPokemonLeaderboard: mode => client.get('/pokemon/leaderboard', { params: { mode } }).then(data),
  getPokemonScores: person => client.get('/pokemon/scores', { params: { person } }).then(data),
  startPokemonRound: (person, mode, generation = null, type = null, generations = null) =>
    client.post('/pokemon/rounds', { person, mode, generation, type, generations }).then(data),
  getPokemonRound: id => client.get(`/pokemon/rounds/${id}`).then(data),
  // cell : case visee (Pokemorpion), null dans les autres modes
  answerPokemon: (id, answer, cell = null) =>
    client.post(`/pokemon/rounds/${id}/answer`, { answer, cell }).then(data),
  pokemonHint: (id, kind) => client.post(`/pokemon/rounds/${id}/hint`, { kind }).then(data),
  finishPokemonRound: id => client.post(`/pokemon/rounds/${id}/finish`).then(data),

  // Apprentissage (langues, bureautique) : progression par personne, correction cote serveur
  getLearningSubjects: person => client.get('/learning/subjects', { params: { person } }).then(data),
  getLearningSubject: (subject, person) => client.get(`/learning/subjects/${subject}`, { params: { person } }).then(data),
  getLesson: (subject, lesson, person) =>
    client.get(`/learning/subjects/${subject}/lessons/${lesson}`, { params: { person } }).then(data),
  answerLesson: (subject, lesson, person, answers) =>
    client.post(`/learning/subjects/${subject}/lessons/${lesson}/answers`, { person, answers }).then(data),
  // Correction d'une phrase (fon) par une locutrice native : corps = l'enregistrement audio (facultatif s'il en
  // existe deja un), fr / target = textes corriges (vides = inchanges). Renvoie la lecon.
  correctPhrase: (subject, lesson, phrase, person, { audio, fr, target }) =>
    client.post(
      `/learning/subjects/${subject}/lessons/${lesson}/phrases/${encodeURIComponent(phrase)}/correction`,
      audio ?? new Blob([]),
      {
        params: { person, fr: fr || undefined, target: target || undefined },
        headers: { 'Content-Type': audio?.type || 'application/octet-stream' }
      }
    ).then(data),
  // version : date de la correction, pour ne pas reecouter un ancien enregistrement en cache
  phraseAudioUrl: (phrase, version) =>
    `${BASE_URL}/learning/phrases/${encodeURIComponent(phrase)}/audio?${new URLSearchParams({ v: version ?? '' })}`,
  // Parcours personnalise de l'enfant : sons etudies (modifiables), series d'exercices, correction
  getChildLearning: () => client.get('/learning/child').then(data),
  addChildSound: sound => client.post('/learning/child/sounds', sound).then(data),
  updateChildSound: (id, sound) => client.put(`/learning/child/sounds/${id}`, sound).then(data),
  deleteChildSound: id => client.delete(`/learning/child/sounds/${id}`),
  getChildExercises: subject => client.get('/learning/child/exercises', { params: { subject } }).then(data),
  // Aventure dont l'enfant est le heros : stats = { courage: 2, ... } ; choice absent = « Continuer »
  getAdventures: () => client.get('/learning/adventures').then(data),
  getAdventure: key => client.get(`/learning/adventures/${key}`).then(data),
  startAdventure: (key, stats) => client.post(`/learning/adventures/${key}/start`, { stats }).then(data),
  resetAdventure: key => client.delete(`/learning/adventures/${key}/game`).then(data),
  advanceAdventure: (key, node, choice) => client.post(`/learning/adventures/${key}/advance`, { node, choice }).then(data),
  // Seance du jour en blocs (gardee pour reprendre) ; POST : une autre, une fois la premiere finie
  getChildSession: () => client.get('/learning/child/session').then(data),
  newChildSession: () => client.post('/learning/child/session').then(data),
  answerChildExercise: answer => client.post('/learning/child/answers', answer).then(data),

  getBooks: (person, status) => client.get('/books', { params: { person, status } }).then(data),
  searchBooks: q => client.get('/books/search', { params: { q } }).then(data),
  // Idees de lecture pour une personne, d'apres ses propres livres lus et notes
  getBookRecommendations: person => client.get('/books/recommendations', { params: { person } }).then(data),
  addBook: book => client.post('/books', book).then(data),
  setBookStatus: (id, person, status, rating) => client.put(`/books/${id}/status`, { person, status, rating }).then(data),
  editBook: (id, book) => client.patch(`/books/${id}`, book).then(data),
  removeBook: (id, person) => client.delete(`/books/${id}`, { params: { person } }),

  // Rendez-vous dicte : ce qui a ete compris de la phrase, puis ajout dans calendrier-foyer
  parseEvent: text => client.post('/calendar/parse', { text }).then(data),
  addEvent: event => client.post('/calendar/events', event).then(data),

  getSurprise: exclude => client.get('/surprise', { params: { exclude } }).then(data),
  pickSurprise: (key, label) => client.post('/surprise/picks', { key, label }),

  // Page discrete /emploi : offres du Google Sheet (lecture seule) + suivi local, CV (un seul fichier)
  getJobStatus: () => client.get('/jobsearch/status').then(data),
  syncJobs: () => client.post('/jobsearch/sync').then(data),
  getJobOffers: () => client.get('/jobsearch/offers').then(data),
  updateJobOffer: (id, changes) => client.patch(`/jobsearch/offers/${id}`, changes).then(data),
  getCvInfo: () => client.get('/jobsearch/cv/info').then(data),
  uploadCv: file =>
    client.post('/jobsearch/cv', file, {
      params: { filename: file.name },
      headers: { 'Content-Type': file.type || 'application/octet-stream' }
    }).then(data),
  cvUrl: () => `${BASE_URL}/jobsearch/cv`,

  // Tri des mails Gmail : connexion OAuth (navigation complete vers Google), tri, mails a valider
  getGmailStatus: () => client.get('/gmail/status').then(data),
  gmailConnectUrl: returnTo => `${BASE_URL}/gmail/oauth/start?${new URLSearchParams({ returnTo })}`,
  disconnectGmail: () => client.delete('/gmail/connection'),
  // Plusieurs minutes possibles (le modele local lit chaque mail)
  sortMails: () => client.post('/gmail/sort').then(data),
  getGmailLabels: () => client.get('/gmail/labels').then(data),
  getPendingMails: () => client.get('/gmail/pending').then(data),
  // Mails deja traites (ranges ou laisses), les plus recents d'abord ; q : recherche (expediteur, objet, etiquette)
  getMailHistory: (params = {}) => client.get('/gmail/history', { params }).then(data),
  // label : etiquette existante ou nouvelle (creee) ; leave : laisser le mail tel quel
  fileMail: (id, label) => client.post(`/gmail/pending/${id}`, { action: 'label', label }).then(data),
  leaveMail: id => client.post(`/gmail/pending/${id}`, { action: 'leave' }).then(data),

  getWeeklyProgress: week => client.get('/progress/weekly', { params: { week } }).then(data)
}

/** Message d'erreur lisible a partir d'une erreur axios. */
export function errorMessage(e, fallback) {
  const detail = e.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}
