# assistant-foyer

Assistant personnel du foyer : un **brief quotidien** prêt vers 6h, accessible depuis une tuile du portail-foyer. Backend Python (FastAPI, SQLite), frontend Vue 3.

## Ce que contient le brief

| Section | Source |
|---|---|
| Agenda du jour (rendez-vous restants) et aperçu de demain (premier rendez-vous et combien d'autres) | calendrier-foyer `GET /api/events` |
| Anniversaires (le jour même, ou rappel dans les 7 jours ; sinon toujours le **prochain à venir**, même dans plusieurs mois ; section absente si aucun anniversaire n'est connu) | personnes du foyer, avec l'âge : calendrier-foyer `GET /api/persons` (`birthDate`) ; amis et famille : événements de l'année à venir dont le titre contient « anniversaire » (`GET /api/events`), prénom tiré du titre, sans âge, sans doublon avec le foyer |
| Sport | règle fixe : 18h30 en semaine, le matin le week-end (`SPORT_*`), avec le programme concret du jour (thème et exercices, `WEEK_PLAN` dans `app/sources/sport.py`) |
| Devoirs de l'enfant (en retard, aujourd'hui, demain, puis le reste de la semaine) | saisis dans l'appli (page **Devoirs**) |
| Budget : « il te reste X € à économiser » par objectif voyage actif, et alertes (catégorie ou total du mois au-delà de son budget, objectif en retard) ; section absente s'il n'y a rien à signaler | budget-foyer `GET /api/brief` (textes prêts) et `GET /api/summary/month/{année}/{mois}` (total), si `BUDGET_URL` est défini |
| Mails : mails rangés depuis le brief précédent (au plus 7 jours ; expéditeur : objet → étiquette, 15 lignes puis renvoi à l'historique), nouvelles étiquettes créées, nombre de mails à valider ; section absente si Gmail n'est pas configuré et connecté | tri Gmail du matin (voir **Tri des mails Gmail**), lu dans la base locale |
| Résultats à checker | foot-results et lol-results (équipes suivies : dernier résultat des 7 derniers jours et prochain match programmé, quelle que soit sa date ; toutes les fiches d'un club en double sont lues), tennis-results (joueurs favoris des tournois en cours) |
| Caméra (hier) | camera-foyer `GET /api/videos/{date}/timeline` (assemblée à 00:15) |
| À regarder ce soir | une série **déjà commencée** (prochain épisode à voir, pour qui, plateforme) et une série **à découvrir** (« à voir » que personne n'a commencée, avec genres, plateforme et résumé ; sinon une recommandation TMDB d'une série suivie), plus un film (« à voir » de quelqu'un, sinon une recommandation TMDB d'un film vu) avec un bouton **+ À voir** qui l'ajoute à la liste « à voir » des films de la personne choisie ; elles changent chaque jour |

Chaque section est construite indépendamment : si une appli ne répond pas, sa section l'indique et le reste du brief est quand même préparé. Le brief est préparé chaque matin à `BRIEF_TIME` (05:45 par défaut) ; le bouton **Actualiser** en refait un avec les données du moment.

## Saisie vocale

Reconnaissance vocale **du navigateur** (Web Speech API : gratuite, rien à configurer ; Chrome, Edge et Safari,
pas Firefox ; le micro doit être autorisé, et la page servie en HTTPS, ce qui est le cas via Tailscale). Un seul
composant (`VoiceInput.vue`, bouton 🎙️) sert à deux endroits :

- **Ajouter un rendez-vous** (carte de la page du brief) : dicter (ou taper) « Rendez-vous dentiste mardi 14h »,
  « dîner chez Paul demain à 20h30 », « réunion le 12 mars de 9h à 10h30 pour Caitlyn ». Le serveur lit la phrase
  par des règles (`app/dictation.py`, sans le modèle) : date (aujourd'hui, demain, après-demain, jour de la semaine,
  « mardi prochain », « le 12 mars », « le 12 », 12/03, « dans 3 jours »), heure ou plage horaire (14h, 14h30,
  « quatorze heures trente », midi, « de l'après-midi »), personnes du foyer citées ; le reste devient le titre.
  Sans heure : toute la journée ; sans fin : une heure. On vérifie (champs modifiables), puis le rendez-vous part
  dans calendrier-foyer (`POST /api/events`) et l'agenda du brief du jour est mis à jour tout de suite.
- **Discuter** : la question dictée est envoyée dès qu'elle est reconnue.

### Alexa (skill « assistant maison »)

`POST /api/alexa` reçoit l'intent `AjouterEvenementIntent` (slots `titre`, `date`, `heure`) et ajoute l'évènement
dans calendrier-foyer, pour toute la famille (une heure), puis met à jour l'agenda du brief. Moment vague : matin
9h, après-midi 14h, soir 19h, nuit 21h (l'heure retenue est annoncée). Sans heure : journée entière.
Un titre contenant « anniversaire » est toujours en journée entière, répété tous les ans. Titre, jour ou heure
incompris (« la semaine prochaine ») : Alexa demande de reformuler.

`AjouterDepenseIntent` (`app/budget.py`) enregistre une dépense à la date du jour dans budget-foyer (`BUDGET_URL`) :
slots `montant` (`AMAZON.NUMBER`, euros entiers), `categorie` et `source` (types personnalisés). La source devient le
libellé de la ligne. La catégorie est cherchée parmi les dépenses de budget-foyer, y compris une partie du nom
(« gaz », « loyer ») ou un synonyme (`SYNONYMS` : cadeaux → Loisirs, courses → Alimentation, essence → Carburant ;
ou saisi dans la console) ; si elle est inconnue, rien n'est enregistré et Alexa cite
celles qui existent.

`MarquerFilmVuIntent`, `AjouterFilmAVoirIntent` et `AjouterSerieAVoirIntent` (`app/media/voice.py`, slot `titreMedia` en
`AMAZON.SearchQuery`) changent la liste d'une seule personne (`ALEXA_PERSON_ID`). Le titre est cherché chez TMDB ; on garde
le nom le plus proche au son et, à égalité, le plus connu, sinon un titre du catalogue au nom proche. Un film déjà vu
redevient « à voir » si on le demande ; une série déjà dans la liste n'est pas touchée (état calculé).

`QueFaireIntent` (`app/child_today.py`, sans slot) répond à l'enfant (`CHILD_NAME`) : devoirs non faits en retard, du jour
et du lendemain, séance d'exercices du jour si elle n'est pas finie, puis idées pour s'amuser (histoire, leçon de fon
pas encore réussie, quiz Pokémon). Devoirs et séance finis : « Tu n'as rien de prévu aujourd'hui, profites-en ! ».

Deux autres intents interrogent tennis-results (`app/tennis.py`), avec un slot `joueur` (`AMAZON.SearchQuery`) :
`DernierMatchJoueurIntent` (tour, tournoi, surface, catégorie, adversaire, score, vainqueur) et
`ProchainMatchJoueurIntent` (adversaire et son statut dans le tableau, ou ce qui manque pour le connaître). Le nom est
reconnu sans accents ni majuscules, au son (« Djokovitch ») et avec une petite faute ; plusieurs joueurs du même nom :
le favori, sinon Alexa demande le prénom. Les rencontres par équipes (Coupe Davis, United Cup) ne sont pas lues.

De même pour foot-results (`app/foot.py`), avec un slot `equipe` (`AMAZON.SearchQuery`) : `DernierMatchEquipeIntent`
(adversaire, domicile ou extérieur, date, compétition, journée ou tour, résultat) et `ProchainMatchEquipeIntent`
(adversaire, domicile ou extérieur, date et heure si elles sont connues, compétition), clubs et sélections. Surnoms et
sigles (« l'OM », « le Barça ») : `ALIASES` dans `app/sources/teams.py` ; « Paris » désigne le PSG.

Les phrases étant les mêmes pour les deux sports, Alexa peut se tromper d'intent : un nom inconnu du sport attendu est
cherché dans l'autre avant de répondre qu'il n'est pas suivi.

Le SDK officiel d'Amazon (`ask-sdk-webservice-support`) vérifie signature, certificat et horodatage, et le skill doit
être `ALEXA_SKILL_ID` ; toute autre requête reçoit une erreur 400.

Seul ce chemin passe par Tailscale Funnel (chemin complet dans la cible) :

```bash
tailscale funnel --bg --set-path=/api/alexa http://localhost:8088/api/alexa
```

## Films, séries, jeux

Page **Films, séries, jeux** : chaque personne du foyer (celles de calendrier-foyer) a son propre statut par titre (à voir / en cours / vu, plus archivé), indépendamment des autres.

- Séries : 5 onglets. Les 4 premiers sont **calculés**, jamais choisis (aucun bouton ne les fixe), à chaque épisode coché, à chaque relecture TMDB, à chaque affichage d'un onglet et au démarrage du backend :
  - **À voir** : aucun épisode vu ;
  - **En cours** : au moins un épisode déjà sorti (date de diffusion passée) n'est pas coché ;
  - **Vues** : tous les épisodes sortis sont vus **et** un épisode futur est annoncé (date connue, pas encore passée) ;
  - **Terminées** : tous les épisodes sortis sont vus et aucun épisode futur n'est annoncé.

  Une série terminée qui annonce un nouvel épisode passe donc en « Vues » (pas en « En cours ») ; le jour d'après sa sortie, s'il n'est pas coché, elle passe en « En cours », même avant la relecture de la fiche (l'épisode annoncé compte alors comme sorti). **Abandonnées** : le seul état manuel. Bouton **Abandonner** sur la fiche (quel que soit l'état) : la série y reste figée ; **Reprendre** la remet dans l'état calculé.
- Doublons : un titre est reconnu par son nom (sans accents ni majuscules ; titre français, d'origine ou du fichier importé) et son année (±1), pas par son image. Une fiche importée sans fiche TMDB, ou une fiche TMDB sans affiche, devient la bonne fiche au lieu d'en créer une seconde ; les doublons déjà en base sont fusionnés au démarrage (statut le plus avancé, épisodes cochés, notes).

- Reste à voir : bandeau (total et détail par année de sortie) ; sur chaque jaquette de série, pastille rouge avec le nombre d'épisodes sortis pas encore vus (rien si elle est à jour). En bas des onglets **En cours** et **Vues** des séries : les épisodes à voir des seules séries de l'onglet, par date de diffusion, 20 par page (`GET /api/media/episodes?status=`) ; une série « Vue » étant à jour par définition, sa liste est vide ; ceux dont TMDB ne donne pas la date sont à la fin. Dates et noms viennent de TMDB, lus avec la fiche (seules les saisons incomplètes sont relues).
- Onglets par type (Films / Séries / Jeux vidéo) et par statut ; jeux regroupés par licence.
- Recherche dans TMDB (films, séries) ou IGDB (jeux) pour ajouter un titre.
- Fiche : type (spin-off si TMDB le signale par mot-clé), années, saisons et épisodes, genres, thèmes (mots-clés TMDB), acteurs principaux avec les autres titres déjà vus par la personne où ils jouent, plateformes en France (abonnement ou gratuit, d'après TMDB/JustWatch ; sinon « non disponible »), prochain épisode, bande-annonce, recommandations TMDB (pour un jeu : date de sortie, plateformes, studio, autres jeux de la licence puis jeux similaires IGDB), note sur 10 et commentaire.
- Cases par épisode (ou toute une saison) : l'état de la série suit les cases. « Déjà tout vu » (recherche) / « Tout marquer vu » (fiche) cochent tous les épisodes sortis.
- **Découvrir** (bouton sur chaque onglet, à volonté ; s'ouvre aussi seul au premier passage sur l'onglet Films) : un titre à la fois, « vu » / « pas vu » (« joué » / « pas joué » pour les jeux), jusqu'au bouton **Arrêter**. Un « vu » ajoute le titre à la liste « vu » ; un jeu « joué » va dans « en cours ». Un 3e choix **À voir** (films, séries ; **À jouer plus tard** pour les jeux) le met dans la liste « à voir » / « à jouer » (« pas vu » ne garde rien). Après un « vu », le suivant est de la même saga (films TMDB) ou licence (jeux IGDB), puis une recommandation de ce titre (TMDB, ou jeux similaires IGDB) ; sinon les plus populaires (TMDB) ou les plus notés (IGDB). Un titre déjà répondu ou déjà dans la liste n'est jamais reproposé. Pour varier, saga et recommandations sont proposées en alternance, et jamais plus de 2 titres d'une même saga / licence à la suite (licence IGDB, saga TMDB, sinon début du nom : « Grand Theft Auto V » et « Grand Theft Auto: Vice City » sont de la même).
- Les fiches sont gardées en base et relues chez TMDB/IGDB : **automatiquement chaque matin à `MEDIA_REFRESH_TIME` (05:00)** pour toutes les séries suivies (films et jeux quand leur fiche a plus de `MEDIA_REFRESH_DAYS` jours), et à l'ouverture d'une fiche ancienne. Bouton **↻ Rafraîchir** sur la page (tout l'onglet) et sur chaque fiche pour le faire tout de suite. Si la source ne répond pas, l'ancienne fiche reste.

### Import initial des séries

`series_vues.json` et `a_voir.json` (« à voir »), plus les 6 séries validées (Reset, Life After Life, The Lazarus Project, Dark Matter, The Devil's Hour, Shining Girls).

- Statut d'après **Mon suivi** : Terminé → vu (tous les épisodes cochés), En cours → en cours (les premiers épisodes cochés d'après **Épisodes restants**), Abandonné → abandonnée. L'état (à voir, en cours…) est ensuite calculé d'après les épisodes cochés. La colonne **Statut** décrit la série elle-même et n'est pas utilisée pour ça.
- **Note /20** → note sur 10.
- Recherche TMDB par **Titre**, **Année début** (ou **Année**) et **Nationalité**. Le rapport final liste les séries non trouvées (gardées telles quelles) et celles **à vérifier** (nom différent, ou ni l'année ni le pays ne confirment : c'est le cas des années « à confirmer »). Les champs du fichier (genre, personnages, notes...) apparaissent sur la fiche (« Mes infos »). Relancer l'import ne duplique rien.

```bash
# fichiers copies dans le volume /data du backend (dossier de la base : l'import refuse les autres) ; --person = id de la personne dans calendrier-foyer
docker exec assistant-foyer-backend python -m app.media.importer --person 1 \
    --vues /data/series_vues.json --a-voir /data/a_voir.json
```

## IA locale (Ollama, gemma3:4b)

Les sections ci-dessus restent **100 % basées sur des règles**. Le modèle local ne sert qu'à deux choses :

- **Intro du brief** : 2-3 phrases rédigées à partir des sections déjà assemblées. Préparée avec le brief de 05:45 ; après **Actualiser** (ou si le brief est fait plus tard), le brief s'affiche tout de suite et l'intro arrive ensuite (`POST /api/brief/today/intro`, environ 1 minute sur le CPU du serveur). Si Ollama ne répond pas, le brief s'affiche sans intro.
- **Chat** (page **Discuter**) : questions en texte, le brief du jour sert de contexte (le modèle n'appelle pas les autres applis). Tous les messages sont gardés en base (table `chat_message`), mais l'écran et le modèle ne voient que ceux du jour : le chat repart à zéro chaque matin. Une question sans réponse du modèle n'est pas enregistrée.

### Musique dans le chat (Spotify)

Dans **Discuter**, une demande de musique (« mets de la musique de Stromae », « mets du Stromae », « trouve-moi l'album Racine carrée de Stromae », « joue la chanson Formidable », « cherche Alors on danse sur Spotify ») est reconnue **par des règles, sans le modèle** : la réponse est immédiate. Les autres questions partent au modèle comme avant.

- Recherche Spotify de l'artiste, de l'album ou du titre demandé (les trois si la demande est vague), flux **client credentials** : pas de compte utilisateur, `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET`.
- Réponse : nom, détails, pochette, et un lien `open.spotify.com` qui ouvre l'appli Spotify si elle est installée (téléphone, tablette), sinon le lecteur web.
- Un seul résultat s'il correspond exactement à la demande ; sinon (plusieurs artistes du même nom, demande vague) les 3 meilleurs, au choix.
- **Pas de lecture à distance** ni de contrôle de lecture (compte gratuit : l'API ne le permet pas).
- « Mets un minuteur », « lance la machine », « trouve-moi une recette » ne sont pas pris pour de la musique.

## Quiz Pokémon

Onglet **Pokémon** : des quiz pour toute la famille, avec un score par personne du foyer (calendrier-foyer) et par mode (points cumulés, parties jouées, record).

- Le Pokédex (numéro, noms français et anglais, génération, types, stats, taille, poids, évolutions, image) est **importé une seule fois** depuis PokeAPI (gratuite, sans clé) dans la base locale ; les quiz ne l'appellent jamais en direct :

```bash
docker exec assistant-foyer-backend python -m app.pokemon.importer   # ~1025 Pokémon, quelques minutes ; relancer met à jour
docker exec assistant-foyer-backend python -m app.pokemon.importer --evolutions   # seulement les méthodes d'évolution, pour un Pokédex importé avant le Pokémorpion
```

- Les parties se jouent côté serveur : la réponse reste cachée jusqu'à la fin. Les noms sont acceptés en français ou en anglais, sans accents ni majuscules, avec une faute de frappe (à partir de 5 lettres).
- Indices cliquables (image en couleur, silhouette, type(s), numéro, génération, taille et poids selon le mode) : 1 point chacun.
- Filtre par génération pour tous les modes.

| Mode | Principe | Points |
|---|---|---|
| Qui est-ce ? | Silhouette noire à reconnaître, révélée en couleur par indice ou à la fin | 5, −1 par indice ou erreur ; 3 erreurs max |
| Double type | Tous les Pokémon de type 1 X et type 2 Y d'une génération | 1 par Pokémon trouvé |
| Toute une génération | Une, plusieurs ou toutes les générations cochées avant de commencer, réunies dans une seule grille (ordre du Pokédex national) ; chaque case pas encore trouvée montre gratuitement le stade (Base, Évolution 1, Évolution 2) et les types dans l'ordre (Type 1, Type 2 s'il existe) ; grille façon Pokédex (une case par numéro, le sprite apparaît à sa place une fois nommé) | 1 par Pokémon trouvé |
| Numéro du Pokédex | Numéro → nom, ou nom → numéro avec « plus grand / plus petit » | 3 ; 3 erreurs (nom) ou 5 essais (numéro) |
| Tout un type | Type choisi avant de commencer ; citer tous ses Pokémon (type 1 ou 2), toutes générations, sans chrono ni limite d'erreurs | 1 par Pokémon trouvé |
| Devine les stats | 6 Pokémon à la suite : pour chacun, choisir la statistique qu'on croit la plus haute ; chaque statistique ne sert qu'une fois. Verdict tour par tour à la fin (égalité au sommet : chacune compte) | 1 par tour bien vu (sur 6) |
| Duel de stats | Deux Pokémon : plus de PV, d'Attaque, plus rapide, plus grand, plus lourd… (jamais d'égalité) | 1 |
| Évolutions | « En quoi évolue X ? » (toute évolution acceptée) ou « De quel Pokémon évolue X ? » | 4, −1 par indice ou erreur |
| L'intrus | Quatre Pokémon, trois partagent un type | 2 (−1 si on demande le type commun) |
| Tous les Pokémon | Citer l'intégralité du Pokédex, toutes générations, dans la même grille façon Pokédex (une case par numéro national) ; la partie est **gardée** (on la reprend à chaque visite, progression par génération) jusqu'à « J'ai fini » | 1 par Pokémon, comptés au fur et à mesure |
| Pokémorpion | Grille 3 × 3 : pour chaque case, un Pokémon qui respecte le critère de sa ligne **et** celui de sa colonne ; chaque Pokémon ne sert qu'une fois | 1 à 5 par case selon la rareté, −1 par erreur dans la case (au moins 1) |

**Pokémorpion** (`app/pokemon/grid.py`) : critères tirés au hasard parmi le type, simple ou double type, la génération,
le stade d'évolution, la méthode d'évolution (pierre, niveau, échange, bonheur), la taille (2 m ou plus, 50 cm ou
moins) et le poids (100 kg ou plus, 5 kg ou moins) ; jamais de seuil sur les statistiques. Les deux types d'un Pokémon
comptent pour un critère de type. Chaque grille tirée peut être remplie avec 9 Pokémon différents, avec si
possible au moins 4 réponses par case. Une case vaut 5 points jusqu'à 5 réponses possibles, 4 jusqu'à 15, 3 jusqu'à 40,
2 jusqu'à 100, sinon 1. Les réponses possibles ne sont jamais affichées ; leur **nombre** l'est à la fin. Les méthodes
d'évolution ne sont proposées qu'une fois importées (`--evolutions`).

**Pokédex** (onglet à côté des quiz, `app/pokemon/pokedex.py`) : tableau de tous les Pokémon importés, trié en cliquant
sur un en-tête, une couleur par type 1. Filtres par génération, type (1 ou 2) et statut : plusieurs choix possibles
dans chacun, et ils se cumulent ; **Réinitialiser** efface filtres et tri. « Évolution 1 » et « Évolution 2 » décrivent la lignée (base → 2e stade →
3e stade). Le statut (starter, légendaire, fabuleux…) vient du numéro du Pokédex, sans import. Les niveaux et les pierres
précises demandent un import `--evolutions` postérieur à l'ajout du tableau.

**Classement** (sous les modes) : points de toutes les personnes du foyer, tous modes additionnés ou pour un mode ;
à égalité de points, même rang (le meilleur record s'affiche d'abord). `GET /api/pokemon/leaderboard?mode=`.

## Assassin's Creed

Onglet **Assassin's Creed** : les 14 époques de la fresque personnelle, dans l'ordre du récit (Odyssey, 431-422 av.
J.-C. → Chronicles: Russia, 1918). Chaque époque regroupe ses jeux et DLC (Ezio : AC II, Brotherhood, Revelations ;
Caraïbes : Black Flag, Freedom Cry…), chacun avec sa **checklist** (sections de missions, séquences, collectibles) et
sa **carte interactive** (image et zones cliquables : toucher une zone filtre la checklist). La section
**Fresque chronologique** affiche la fresque personnelle (voir plus bas).

- Le contenu est **écrit dans le code** (`backend/app/assassins/catalog.json`, format décrit dans son champ `_doc`) et se
  remplit jeu par jeu. **Rempli : Shadows** (source : `doc/ac-shadows-source.md`) : carte schématique des 9 provinces
  (ordre de progression et niveau), 84 missions (Prologue, Actes 1 à 3, Épilogue), Opportunités par province,
  compteur de Contrats, châteaux et forts, 22 types de collectibles en **compteurs par province** (nombre trouvé + total
  saisi à la main), 52 pièces d'armure légendaire avec leur lieu. Ce qui ne concerne que **Naoe** ou **Yasuke** porte
  sa pastille, et un filtre « Naoe seulement / Yasuke seulement » masque ce qui concerne l'autre.
- La progression est **commune au foyer** (table `ac_progress`, une ligne par élément coché, clé
  `<id du jeu>/<id de l'élément>` : ne jamais changer un id déjà utilisé). `GET /api/assassins`,
  `PUT /api/assassins/progress` (`{key, done}`). Compteurs : table `ac_counter`, clé `<jeu>/<section>/<compteur>/<zone>`,
  `PUT /api/assassins/counter` (`{key, count?, total?, clear_total?}`).

### Fresque chronologique (texte personnel, hors du dépôt)

Le dépôt est public : la fresque elle-même n'y est **jamais**. Seul l'affichage y est (`AcFresque.vue`, `AcRich.vue`) ;
le contenu est **un fichier JSON déposé sur le serveur**, servi par `GET /api/assassins/fresque` (404 tant qu'il
n'est pas déposé, 500 s'il est mal formé ; relu dès qu'il change, sans redémarrage).

- Emplacement : `AC_FRESQUE_FILE`, sinon `fresque/fresque.json` à côté de la base, soit dans le conteneur
  `/data/fresque/fresque.json` (sur le serveur : `/var/lib/assistant-foyer/fresque/fresque.json`).
- Format : `{title, lede, eras: [{name, dates, color}], sections: [{id, title, blocks}]}`, blocs `p`, `note`, `warn`
  (mise en garde), `h3`, `threads` (fil rouge), `chain` (lignée : générations de cartes), `callout` (encadré, chaque
  paragraphe pouvant être une mise en garde `warn: true`), `timeline` (frise, filtrable par jeu et par type),
  `groups`, `table`, `quote`, `list`, `links`. Le texte riche est une liste `{t, b?, href?}` : jamais de HTML brut.
- Le fichier est produit **une fois** depuis le PDF de la fresque par un convertisseur gardé hors du dépôt (dossier privé
  `assistant-foyer-prive/fresque/` : `extract.py` puis `convert.py`). Les encadrés de mise en garde (« Je n'ai pas vu
  cette parenté confirmée ailleurs », « Les wikis divergent… ») restent dans un encadré d'avertissement distinct.

## Apprentissage

Onglet **Apprendre** : des leçons avec exercice corrigé, une progression par niveau et un suivi par personne du foyer (calendrier-foyer).

- Le contenu est **écrit dans le code** (`backend/app/learning/content/`), relu et versionné : rien à importer.
- Une leçon = un contenu (explication, vocabulaire à écouter avec la voix du navigateur) + un exercice. La correction se fait côté serveur ; les réponses n'arrivent qu'avec la correction. Les réponses écrites sont acceptées sans accents, ponctuation ni majuscules, avec une faute signalée à partir de 6 lettres.
- Une leçon est réussie à **70 %** ; le niveau suivant s'ouvre quand toutes les leçons du niveau sont réussies. Le meilleur score et le nombre d'essais sont gardés.
- Moteur générique (`app/learning/engine.py`, `catalog.py`) : une nouvelle matière (par exemple un parcours de lecture) est un fichier de contenu de plus.

| Matière | Niveaux | Exercices |
|---|---|---|
| Anglais, Espagnol | Débutant, Intermédiaire, Avancé | traduction à écrire et choix multiples générés à partir du vocabulaire, plus des questions de grammaire |
| Fon | Débutant (salutations) ; suivants à venir | choix multiples seulement ; contenu issu d'une recherche web, **à vérifier** par une locutrice native : bouton « Corriger » par phrase (enregistrement audio + textes corrigés, qui remplacent l'original dans la leçon et l'exercice) |
| Word, Excel, PowerPoint | Débutant, Intermédiaire, Avancé, Expert | quiz à choix multiples avec explication (version française de Microsoft 365) |

## Livres

Onglet **Livres** : liste de lecture par personne (à lire / en cours / lu, note sur 10), comme les films mais
simplifiée. La recherche passe par [Open Library](https://openlibrary.org/developers/api) (gratuite, sans clé) ;
un livre ajouté à la main (titre, auteur) reçoit la couverture du premier résultat Open Library qui en a une,
sinon on peut donner l'adresse d'une image ou s'en passer. Un livre est partagé : chacun a son statut et sa note.

Onglet **✨ Idées pour toi** : des livres à découvrir pour la personne choisie, d'après **ses** livres (chacun ses
goûts) : les sujets Open Library et les auteurs des livres qu'elle a aimés (note ≥ 7, ou lu / en cours sans note)
donnent des pistes, les sujets des livres qu'elle n'a pas aimés (note ≤ 4) les écartent. Ni ses livres, ni plus de
deux livres d'un même auteur ; chaque idée dit pourquoi (« Du même auteur que… », « Parce que tu as aimé… »).
Calculées une fois par jour et par liste de lecture.

## Surprise-moi

Carte tout en haut de la page du brief, avant le brief : une idée au hasard pour le week-end, parmi une recette de recettes-frigo (recettes perso
et favoris, `RECIPES_URL`), un film ou une série « à voir » de quelqu'un du foyer, ou une activité simple (liste
dans `app/surprise.py`). « Une autre idée » relance ; « C'est parti ! » retient l'idée, qui n'est plus proposée
pendant 30 jours (recettes-frigo ne garde pas ce qui a été cuisiné).

## Progrès de la semaine

Page **Progrès** : résumé de la semaine (lundi → dimanche) de l'enfant (`CHILD_NAME`, retrouvé dans les personnes
de calendrier-foyer), avec navigation semaine par semaine : devoirs à rendre dans la semaine (faits, pas faits,
à faire), quiz Pokémon (parties, points par mode, meilleure partie, écart avec la semaine d'avant) et parcours
personnalisé d'Apprendre (réussite en français et en maths par type d'exercice, éléments à revoir). Chaque
rubrique est une fonction de `SOURCES` dans `app/progress.py` : y ajouter une fonction suffit.

## Apprendre : parcours personnalisé de l'enfant

Carte en tête de la page Apprendre, titrée du prénom `CHILD_NAME` (route `/apprendre/enfant`). Pas de niveaux ni
de déblocage : les exercices sont tirés du contenu réellement vu, et ce qui a été raté dans les 30 derniers jours
revient plus souvent (les deux derniers sons ajoutés aussi). Un exercice à la fois, en grand,
avec la voix du navigateur (🔊) ; correction du moteur des leçons (majuscules et ponctuation ignorées, une faute
de frappe tolérée et signalée) avec en plus les accents et traits d'union oubliés signalés.

- **Séance du jour** (~30 min), en 4 blocs toujours dans le même ordre : **lecture** (lettres → syllabes → mots →
  phrases, chaque temps de réponse est mesuré sans être montré), **écriture** (trouver la lettre entendue, écoute,
  dictée, recopier), **problèmes** (additions et soustractions posées, sans retenue, jusqu'à la centaine) et
  **nombres** (lire ou reconnaître un nombre jusqu'à 999 ; la moitié dans 70-99). Gardée en base : on la reprend où
  elle s'est arrêtée dans la journée. Nombre d'exercices et durées : constantes en tête de
  `app/learning/child_session.py`. Les onglets **Français libre** et **Maths libre** (séries de 10) restent à côté.
- **Mascotte** : un petit renard-luciole dessiné pour l'appli (`MascotFriend.vue`, SVG et CSS, animations coupées si
  l'appareil demande de les réduire) donne les consignes et réagit, toujours avec bienveillance (phrases : `mascot.js`).
- **« Lis-moi ça »** (option, désactivée par défaut, case dans l'onglet **Sons**, propre à l'appareil) : la reconnaissance
  vocale du navigateur écoute l'enfant lire un mot, une phrase ou un nombre. Comparaison tolérante (`readAloud.js`) ;
  un doute n'est jamais enregistré comme une erreur, l'enfant valide elle-même. Chrome envoie la voix à Google.
- **Vitesse de lecture** : temps médian par étape de la semaine comparé aux deux précédentes (phrases : par mot ; au
  moins 5 mesures de chaque côté). Seuls les progrès d'au moins 5 % sont affichés ; sinon, seulement le nombre de mots
  lus. Une mesure est ignorée si la page a été quittée, si le modèle a été écouté avant de lire, ou si elle est
  aberrante. La page de l'enfant ne montre que des encouragements ; réussite et points à revoir sont dans Progrès.
- **Français** (méthode syllabique, par les sons) : lecture (auto-évaluation « je sais lire » / « pas encore »,
  puis écoute pour vérifier), écoute (la voix dit une syllabe, choisir la bonne graphie), dictée (syllabe, mot ou
  phrase courte à écrire), écriture (recopier). Onglet **Sons** : ajouter, modifier ou supprimer un son (graphie,
  syllabes, mots, phrases) au fil de l'école. Sons préchargés : f, j, r, l, ou, eu.
- **Maths** (nombres) : chiffres → lettres, lettres → chiffres, nombre dicté à écrire en chiffres, dizaines et
  unités, et un peu de calcul sans retenue (1 exercice sur 10). Environ six nombres sur dix dans 70-99
  (soixante-dix, quatre-vingts, quatre-vingt-dix). Orthographe traditionnelle et rectifiée (1990) acceptées.
- API `/api/learning/child` : `GET` (prénom, sons, bilan de la semaine), `POST /sounds`, `PUT|DELETE /sounds/{id}`,
  `GET /exercises?subject=francais|maths`, `GET|POST /session` (séance du jour, une autre), `POST /answers`.

### Aventure dont l'enfant est le héros

Carte **Aventure** de la page Apprendre, à côté de « Lecture et nombres » (route `/apprendre/aventure`) : l'enfant répartit quelques points entre des caractéristiques, puis
lit l'histoire et choisit. Un choix peut lancer un dé (1 à 6 + points, comparé à une difficulté) ; le résultat change la
façon dont la scène se raconte, jamais la possibilité de continuer. La partie est gardée en base (`child_adventure`, une par histoire) ; **Recommencer
l'aventure** l'efface, après confirmation, et repart de la répartition des points.

Moteur générique (`app/learning/adventure.py`) ; **une histoire = un fichier JSON** dans `ADVENTURES_DIR`
(`/data/adventures` en prod, soit `/var/lib/assistant-foyer/adventures` sur le serveur), hors du dépôt. Relu à chaque
demande : pas besoin de redémarrer. Sans histoire là-bas, la démonstration
[`demo.json`](backend/app/learning/content/adventures/demo.json) est proposée ; elle sert aussi de modèle.

- En tête : `title`, `intro`, `stats` (`key`, `label`, `icon`), `points` à répartir, `start` (premier chapitre), `nodes`.
- Chapitre : `title`, `text` (liste de paragraphes), puis **une** sortie : `choices`, `next` (simple suite) ou
  `end: true`. `reading: true` fait lire une phrase déjà vue en classe, puis raconte `after`.
- Choix sans dé : `label`, `goto`, `text` facultatif. Avec dé : `label`, `stat`, `difficulty` (2 à 12), `success` et
  `otherwise` (chacun `text` et `goto`).
- `{prenom}` est remplacé par `CHILD_NAME`. Un fichier mal écrit (suite inconnue, aucune fin possible, champ inconnu…)
  est signalé sur la page, sans gêner les autres.
- API `/api/learning/adventures` : `GET`, `GET /{histoire}`, `POST /{histoire}/start`, `POST /{histoire}/advance`,
  `DELETE /{histoire}/game` (efface la partie).

## Recherche d'emploi

Onglet **Recherche d'emploi** (`/emploi`) : les offres repérées par les **deux recherches automatiques** (tenues
ailleurs), chacune dans son Google Sheet : « Recherche emploi » (postes QSE) et « Recherche emploi - autre secteur »
(admin, accueil, logistique). **Lecture seule** : rien n'est jamais écrit dans les Sheets, pour ne pas gêner les
recherches.

- Lecture par l'**API Google Drive**, avec l'autorisation Gmail (même projet Google Cloud, scope `drive.readonly`
  ajouté) : pour chaque titre exact (`JOBSEARCH_QSE_TITLE`, `JOBSEARCH_OTHER_TITLE`), le Sheet le plus récemment
  modifié, jamais une « archive », exporté en CSV. Relu toutes les `JOBSEARCH_REFRESH_HOURS` heures, au démarrage, à
  chaque ouverture de la page et par « Mettre à jour ». Tant que Drive n'est pas autorisé, `JOBSEARCH_SHEET_URL` (Sheet
  QSE publié en CSV) sert encore.
- **Une offre = un lien** (sans le « / » final) : revue dans une nouvelle version du Sheet ou dans l'autre recherche,
  elle met à jour sa ligne, jamais de doublon (les doublons d'avant sont fusionnés). Sa date est celle de la première
  recherche qui l'a trouvée, son origine (QSE / autre secteur) celle du premier Sheet. Sans lien : intitulé + entreprise.
- Colonnes lues **par leur nom** (l'ordre peut changer) : date, intitulé, entreprise, plateforme, lien, lieu,
  mission, salaire, horaires, type de contrat, adresse, mail et téléphone de contact, date de candidature, statut et
  notes du Sheet. Les autres colonnes sont **gardées telles quelles** et affichées (`extra`).
- Statut local, modifiable dans l'appli et gardé en base seulement : à postuler (par défaut), candidaté, entretien
  obtenu, refusé, sans réponse, poste pourvu ou clos (et « pas intéressée », ancien statut), plus « à vérifier
  manuellement » pour une offre à regarder avant de la valider. Notes locales. Filtres par
  recherche et par statut.
- Code couleur du statut local (liseré de la carte, menu, pastille des filtres) : à postuler bleu, à vérifier
  manuellement ambre, candidaté violet, entretien obtenu vert vif, refusé rouge, sans réponse gris clair, poste
  pourvu ou clos gris foncé, pas intéressée beige.
- Un CV (PDF, Word, OpenDocument, 10 Mo au plus), remplacé à chaque envoi, rangé dans `JOBSEARCH_DIR/jobsearch`.
- API : `GET /api/jobsearch/status`, `POST /api/jobsearch/sync`, `GET /api/jobsearch/offers`,
  `PATCH /api/jobsearch/offers/{id}`, `POST /api/jobsearch/cv?filename=` (corps = le fichier), `GET /api/jobsearch/cv`,
  `GET /api/jobsearch/cv/info`. Ni Gmail ni `JOBSEARCH_SHEET_URL` : `{"configured": false}`, liste vide.

**Autoriser Drive (une fois)** : activer l'« API Google Drive » dans le projet Google Cloud de Gmail, ajouter le scope
`.../auth/drive.readonly` à l'écran de consentement, puis onglet **Mails** → « Autoriser aussi Google Drive ».

À venir : résumé des mails importants (Gmail, lecture seule), une fois l'OAuth fait.

## Tri des mails Gmail

Onglet **Mails** : un seul compte Gmail (scope `gmail.modify`, plus `drive.readonly` pour la recherche d'emploi), connecté une fois avec le bouton **Connecter Gmail**.

- **Connexion OAuth** : `GET /api/gmail/oauth/start` redirige vers Google (`access_type=offline`, `prompt=consent` :
  Google renvoie toujours un refresh token) ; `GET /api/gmail/oauth/callback` vérifie le `state` (usage unique,
  10 min), échange le code et garde le refresh token en base (table `gmail_account`). Ni le token ni le code
  n'apparaissent dans les journaux (le code et le state sont masqués dans les journaux d'accès d'uvicorn).
  Autorisation expirée ou retirée (`invalid_grant`) : la page et le brief demandent de reconnecter.
- **Chaque matin à `GMAIL_SORT_TIME` (05:15)**, avant le brief : mails de la boîte de réception non lus, OU marqués
  importants, OU reçus depuis minuit (`in:inbox (is:unread OR is:important OR after:<minuit>)`), au plus
  `GMAIL_MAX_PER_RUN` ; un mail déjà vu (table `gmail_mail`) n'est jamais retraité. Bouton **Trier maintenant**.
- **Classement** : le modèle local reçoit les étiquettes existantes, l'expéditeur, l'objet, un extrait du corps
  (texte, ou HTML sans balises, 1 200 caractères) et les étiquettes déjà données à cet expéditeur ; il répond en JSON
  (étiquette existante ou nouvelle, confiance 0-100, autres pistes). Classement automatique (étiquette appliquée,
  créée si besoin, mail archivé et marqué lu) **seulement si** : la confiance atteint `GMAIL_AUTO_CONFIDENCE` (80)
  pour une étiquette existante, `GMAIL_AUTO_CONFIDENCE_NEW_LABEL` (90) pour une nouvelle, **et** l'étiquette ne
  contredit pas celle choisie à la main pour un mail du même expéditeur. Sinon le mail va dans **À valider**, avec
  les suggestions et la raison. Si le modèle ou Gmail ne répond pas pour un mail, il n'est pas enregistré : repris au
  tri suivant.
- **À valider** : une suggestion en un clic, une autre étiquette (existante ou nouvelle, saisie avec complétion), ou
  **Laisser tel quel** (rien n'est touché dans Gmail, le mail n'est plus proposé).
- **Détail** : **Trier maintenant** affiche chaque mail de ce tri (expéditeur : objet → étiquette, ou « à valider ») ;
  `POST /api/gmail/sort` le renvoie dans `mails`. **Historique** : tous les mails rangés ou laissés, les plus récents
  d'abord, avec recherche (expéditeur, objet, étiquette) ; `GET /api/gmail/history?q=&limit=50&offset=0`.

Mise en place : Google Cloud Console → API Gmail activée, écran de consentement (application « externe » en mode
test avec son adresse en utilisateur test : dans ce mode Google **expire le refresh token au bout de 7 jours** ; le
publier évite de reconnecter chaque semaine), identifiant OAuth « Application Web » avec `GMAIL_REDIRECT_URI` en URI
de redirection autorisée, exactement. Cette adresse doit arriver au backend.

## Lancer en local

```bash
# Backend (Python 3.12+)
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows ; sous Linux : source .venv/bin/activate
pip install -r requirements-dev.txt
uvicorn app.main:create_app --factory --reload --port 8088

# Frontend
cd frontend
npm install
npm run dev                     # http://localhost:5181
```

Tests et lint du backend : `pytest` (couverture dans `coverage.xml`), `ruff check .` et `ruff format --check .`.

## Configuration (variables d'environnement)

| Variable | Défaut | Rôle |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./assistant.db` | base SQLite (dans l'image Docker : `/data/assistant.db`) |
| `TIMEZONE` | `Europe/Paris` | fuseau du foyer |
| `CORS_ALLOWED_ORIGINS` | dev 5181 + `https://serveur-foyer.tail0af124.ts.net:8289` | origines du frontend |
| `CALENDAR_URL`, `CAMERA_URL`, `FOOTBALL_URL`, `TENNIS_URL`, `LOL_URL` | `http://localhost:808x` | API des autres applis (en prod : adresses du réseau Docker) |
| `RECIPES_URL`, `RECIPES_APP_URL` | `http://localhost:8085`, `https://serveur-foyer.tail0af124.ts.net:8287` | API de recettes-frigo (Surprise-moi) et adresse de l'appli (liens vers les recettes) |
| `BUDGET_URL` | (vide) | API de budget-foyer (ex. `http://localhost:8083`) ; vide = pas de section Budget dans le brief |
| `ALEXA_PERSON_ID` | `1` | personne (id de calendrier-foyer) dont Alexa change la liste films et séries |
| `BUDGET_MONTHLY_CAP` | `3000` | plafond des dépenses du mois en euros, toutes catégories confondues (hors épargne) ; `0` = pas de plafond |
| `BRIEF_TIME` | `05:45` | heure de préparation du brief |
| `SPORT_WEEKDAY_TIME`, `SPORT_WEEKEND_LABEL` | `18:30`, `le matin` | règle du sport |
| `FOOTBALL_TEAMS`, `LOL_TEAMS` | `Lyon,Paris Saint-Germain,Real Madrid` / `Karmine Corp,Fnatic` | équipes suivies ; le nom est retrouvé même écrit autrement (« Paris Saint Germain », « Paris SG » et « PSG » donnent la même équipe : accents, tirets, alias connus, sigle, « FC »/« Club » ignorés, petite faute de frappe ; `app/sources/teams.py`) |
| `CHILD_NAME` | (vide) | prénom affiché dans le brief pour les devoirs et enfant de la page Progrès, à définir sur le serveur |
| `TMDB_API_KEY` | (vide) | clé API TMDB (v3) ou jeton de lecture (v4) ; vide = recherche films/séries désactivée |
| `TMDB_LANGUAGE`, `TMDB_REGION` | `fr-FR`, `FR` | langue des fiches, pays des plateformes |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` | (vide) | application Spotify (developer.spotify.com/dashboard) pour la recherche musicale du chat (client credentials) ; vide = recherche musicale désactivée |
| `SPOTIFY_MARKET` | `FR` | pays des titres proposés |
| `IGDB_CLIENT_ID`, `IGDB_CLIENT_SECRET` | (vide) | application Twitch (dev.twitch.tv/console) donnant accès à IGDB ; le serveur obtient lui-même le jeton (OAuth2 client credentials) ; vide = jeux désactivés |
| `MEDIA_REFRESH_DAYS` | `7` | âge au-delà duquel une fiche de film ou de jeu est relue |
| `MEDIA_REFRESH_TIME` | `05:00` | relecture automatique des fiches suivies (séries : chaque jour) |
| `JOBSEARCH_QSE_TITLE`, `JOBSEARCH_OTHER_TITLE` | `Recherche emploi`, `Recherche emploi - autre secteur` | titres exacts des deux Google Sheets lus sur Drive (vide = recherche ignorée) |
| `JOBSEARCH_SHEET_URL` | (vide) | adresse CSV du Sheet QSE publié, utilisée tant que Drive n'est pas autorisé |
| `JOBSEARCH_REFRESH_HOURS` | `6` | intervalle de relecture des Sheets |
| `JOBSEARCH_DIR` | (dossier de la base, `/data` en prod) | où ranger le CV |
| `FON_AUDIO_DIR` | (dossier de la base, `/data` en prod) | où ranger les enregistrements des corrections du fon (sous-dossier `fon-audio`) |
| `ADVENTURES_DIR` | (`adventures` à côté de la base, `/data/adventures` en prod) | histoires de l'aventure de l'enfant (fichiers JSON, jamais dans le dépôt) |
| `AC_FRESQUE_FILE` | (`fresque/fresque.json` à côté de la base, `/data/fresque/fresque.json` en prod) | fresque chronologique Assassin's Creed (JSON, jamais dans le dépôt) |
| `JOBSEARCH_PERSON_NAME` | (vide) | prénom affiché sur la page (« CV de … »), à définir sur le serveur |
| `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET` | (vide) | identifiant OAuth « Application Web » de Google Cloud ; vides = tri des mails non configuré |
| `GMAIL_REDIRECT_URI` | (vide) | adresse de retour OAuth, déclarée telle quelle chez Google (ex. `https://serveur-foyer.tail0af124.ts.net:8389/api/gmail/oauth/callback`) |
| `GMAIL_SORT_TIME` | `05:15` | tri automatique du matin (avant `BRIEF_TIME`) |
| `GMAIL_MAX_PER_RUN` | `30` | mails traités au plus par tri (~15-30 s chacun pour le modèle sur le CPU) ; les suivants au tri d'après |
| `GMAIL_AUTO_CONFIDENCE`, `GMAIL_AUTO_CONFIDENCE_NEW_LABEL` | `80`, `90` | confiance minimale (0-100) pour ranger sans demander, dans une étiquette existante / nouvelle |
| `ALEXA_SKILL_ID` | identifiant du skill « assistant maison » | seul skill Alexa accepté par `POST /api/alexa` |
| `OLLAMA_URL` | `http://localhost:11434` | API d'Ollama (en prod : `http://assistant-ollama:11434`) ; vide = IA désactivée |
| `OLLAMA_MODEL` | `gemma3:4b` | modèle utilisé |
| `OLLAMA_TIMEOUT_SECONDS` | `180` | au-delà, pas d'intro / le chat répond « indisponible » |

## Déploiement

- Backend : `backend/Dockerfile` (port 8088, volume `/data` pour la base).
- Frontend : `frontend/Dockerfile` (nginx, port 80).
- Accès **uniquement via Tailscale** (HTTPS), sauf `/api/alexa` (Funnel, voir **Alexa**) : backend 8388, frontend 8289 (8189 côté HTTP, 8188 étant pris par lolmanager-frontend), pas de port HTTP publié sur le réseau local.

### Appli de l'enfant « Apprendre - <prénom> » (PWA, port 8291)

Une appli à part pour la tablette : seulement les cartes **Lecture et nombres** et **Aventure** du parcours de l'enfant,
sans aucun lien vers le reste de l'assistant, sans sélecteur de personne (le parcours enfant n'en a pas), ni gestion
des sons, ni « Recommencer l'aventure » (réservés aux parents, depuis l'onglet Apprendre). Même backend, même base :
la progression est exactement celle de l'onglet Apprendre.

- Code : `frontend/caitlyn.html`, `frontend/src/caitlyn/` (réutilise les composants du parcours), build
  `npm run build:caitlyn` (`vite.caitlyn.config.js`, sortie `dist-caitlyn`), dev `npm run dev:caitlyn` puis
  `http://localhost:5182/caitlyn.html`.
- **Installable** (manifest, icônes 192/512 et maskable, service worker sans cache) : dans Chrome sur la tablette,
  menu ⋮ → « Installer l'application ». Le nom d'installation (`APP_TITLE`) est donné au build, jamais dans le dépôt.
- Son nginx (`nginx.caitlyn.conf`) sert l'appli et ne relaie vers le backend que ses 7 routes, méthode par méthode
  (`/api/learning/child` GET, `.../child/exercises` GET, `.../child/session` GET/POST, `.../child/answers` POST,
  `/api/learning/adventures` GET, `.../adventures/{histoire}` GET, `.../{histoire}/start|advance` POST) ; tout autre
  `/api/...` répond 404. L'appli appelle `/api` sur sa propre origine : elle n'a pas besoin du port 8388.

```yaml
  assistant-foyer-caitlyn:
    build:
      context: ./assistant-foyer/frontend
      dockerfile: Dockerfile.caitlyn
      args:
        APP_TITLE: ${CAITLYN_APP_TITLE}   # "Apprendre - <prenom>", dans le .env du serveur
    container_name: assistant-foyer-caitlyn
    restart: unless-stopped
    depends_on:
      - assistant-foyer-backend
    ports:
      - "127.0.0.1:8191:80"   # pas sur le reseau local : seulement via Tailscale
```

```bash
sudo tailscale serve --bg --https=8291 http://localhost:8191
# puis, sur la tablette : https://serveur-foyer.tail0af124.ts.net:8291
```

### Service Ollama (docker-compose partagé)

À ajouter au `docker-compose.yml` du serveur. Ollama n'a **pas de port publié** : seul le backend l'appelle, par le réseau Docker interne.

```yaml
  assistant-ollama:
    image: ollama/ollama:latest
    container_name: assistant-ollama
    restart: unless-stopped
    volumes:
      - assistant-ollama:/root/.ollama
    environment:
      OLLAMA_KEEP_ALIVE: 30m        # garde le modele en memoire entre deux questions
    mem_limit: 6g

  assistant-foyer-backend:
    # ... (existant)
    depends_on:
      - assistant-ollama
    environment:
      OLLAMA_URL: http://assistant-ollama:11434
      OLLAMA_MODEL: gemma3:4b
      TMDB_API_KEY: ${TMDB_API_KEY}   # dans le .env du serveur, jamais dans le depot
      IGDB_CLIENT_ID: ${IGDB_CLIENT_ID}
      IGDB_CLIENT_SECRET: ${IGDB_CLIENT_SECRET}
      SPOTIFY_CLIENT_ID: ${SPOTIFY_CLIENT_ID}
      SPOTIFY_CLIENT_SECRET: ${SPOTIFY_CLIENT_SECRET}
      GMAIL_CLIENT_ID: ${GMAIL_CLIENT_ID}
      GMAIL_CLIENT_SECRET: ${GMAIL_CLIENT_SECRET}
      GMAIL_REDIRECT_URI: ${GMAIL_REDIRECT_URI}

volumes:
  assistant-ollama:
```

Puis, une seule fois, télécharger le modèle dans le nouveau volume (le volume de test `ollama-test` n'est pas réutilisé) :

```bash
docker compose up -d assistant-ollama
docker exec assistant-ollama ollama pull gemma3:4b
docker exec assistant-ollama ollama list      # verifier
```

Les tables `chat_message`, `title`, `person_title`, `episode_view`, `discover_swipe` (les réponses de l'ancienne table `film_swipe` y sont reprises), `pokemon`, `quiz_round`, `learning_progress`, `book`, `person_book`, `surprise_pick`, `job_offer`, `child_sound`, `child_attempt`, `child_session`, `child_adventure`, `gmail_account`, `gmail_mail`, les colonnes `brief.intro`, `chat_message.data`, `child_attempt.session_id`, `child_attempt.duration_ms` et `discover_swipe.family` sont créées automatiquement au démarrage du backend sur une base existante.
