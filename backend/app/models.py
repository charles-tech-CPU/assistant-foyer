"""Tables de l'assistant : devoirs, series/films/jeux, briefs prepares, historique du chat."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class Homework(Base):
    """Un devoir saisi le soir : matiere, consigne, date de rendu, fait ou non."""

    __tablename__ = "homework"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject: Mapped[str] = mapped_column(String(60))
    description: Mapped[str] = mapped_column(Text)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Brief(Base):
    """Brief d'un jour, tel qu'il a ete prepare (sections en JSON)."""

    __tablename__ = "brief"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime)
    content: Mapped[str] = mapped_column(Text)
    # Introduction redigee par le modele local ; vide si Ollama n'a pas repondu.
    # (Mapped[str] + nullable : SQLAlchemy 2.0.36 ne lit pas "str | None" sous Python 3.14.)
    intro: Mapped[str] = mapped_column(Text, nullable=True)


class ChatMessage(Base):
    """Un message du chat : tout est garde en base, l'ecran n'affiche que ceux du jour."""

    __tablename__ = "chat_message"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    role: Mapped[str] = mapped_column(String(10))  # user ou assistant
    content: Mapped[str] = mapped_column(Text)
    # Donnees affichees avec la reponse, en JSON : {"music": [resultats Spotify]} pour une recherche musicale.
    data: Mapped[str] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Title(Base):
    """
    Un film, une serie ou un jeu du catalogue du foyer, partage par tous. La fiche TMDB/IGDB est gardee
    en JSON (data) et relue de temps en temps ; source "manual" = titre importe que TMDB n'a pas trouve.
    """

    __tablename__ = "title"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), index=True)  # FILM, SERIE ou JEU
    source: Mapped[str] = mapped_column(String(10))  # tmdb, igdb, manual (ou rawg : anciens jeux)
    external_id: Mapped[str] = mapped_column(String(20), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    year: Mapped[int] = mapped_column(Integer, nullable=True)
    poster_url: Mapped[str] = mapped_column(String(300), nullable=True)
    data: Mapped[str] = mapped_column(Text, default="{}")
    fetched_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class PersonTitle(Base):
    """Le statut d'une personne du foyer (id de calendrier-foyer) pour un titre, independant des autres."""

    __tablename__ = "person_title"
    __table_args__ = (UniqueConstraint("person_id", "title_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_id: Mapped[int] = mapped_column(Integer, index=True)
    title_id: Mapped[int] = mapped_column(ForeignKey("title.id"), index=True)
    # A_VOIR, EN_COURS ou VU ; series : A_VOIR, EN_COURS, VU ou TERMINE, toujours calcule (library.series_state).
    status: Mapped[str] = mapped_column(String(10))
    rating: Mapped[int] = mapped_column(Integer, nullable=True)  # note personnelle sur 10
    note: Mapped[str] = mapped_column(Text, nullable=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)  # films et jeux seulement
    # Series : abandonnee (seul etat choisi a la main), quel que soit l'etat calcule.
    abandoned: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class EpisodeView(Base):
    """Un episode vu par une personne."""

    __tablename__ = "episode_view"
    __table_args__ = (UniqueConstraint("person_id", "title_id", "season", "episode"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_id: Mapped[int] = mapped_column(Integer)
    title_id: Mapped[int] = mapped_column(ForeignKey("title.id"), index=True)
    season: Mapped[int] = mapped_column(Integer)
    episode: Mapped[int] = mapped_column(Integer)
    seen_at: Mapped[datetime] = mapped_column(DateTime)


class DiscoverSwipe(Base):
    """
    Reponse "vu" / "pas vu" a un titre propose par "Decouvrir" (film, serie ou jeu) : jamais repropose.
    related : titres proches (meme saga ou licence, recommandations), proposes en priorite apres un "vu".
    """

    __tablename__ = "discover_swipe"
    __table_args__ = (UniqueConstraint("person_id", "kind", "external_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_id: Mapped[int] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(10))  # FILM, SERIE ou JEU
    external_id: Mapped[str] = mapped_column(String(20))  # id TMDB (films, series) ou IGDB (jeux)
    seen: Mapped[bool] = mapped_column(Boolean)
    related: Mapped[str] = mapped_column(Text, default="[]")
    # Saga / licence du titre (ex. "grand theft auto") : evite de proposer la meme a la suite.
    family: Mapped[str] = mapped_column(String(100), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Pokemon(Base):
    """
    Un Pokemon du Pokedex national (forme par defaut), importe une fois depuis PokeAPI (app/pokemon/importer.py) :
    les quiz ne l'interrogent jamais en direct. Taille en decimetres et poids en hectogrammes, comme PokeAPI.
    """

    __tablename__ = "pokemon"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)  # numero du Pokedex national
    name_fr: Mapped[str] = mapped_column(String(60))
    name_en: Mapped[str] = mapped_column(String(60))
    generation: Mapped[int] = mapped_column(Integer, index=True)
    type1: Mapped[str] = mapped_column(String(20))  # nom anglais PokeAPI : fire, water...
    type2: Mapped[str] = mapped_column(String(20), nullable=True)
    hp: Mapped[int] = mapped_column(Integer)
    attack: Mapped[int] = mapped_column(Integer)
    defense: Mapped[int] = mapped_column(Integer)
    sp_attack: Mapped[int] = mapped_column(Integer)
    sp_defense: Mapped[int] = mapped_column(Integer)
    speed: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    weight: Mapped[int] = mapped_column(Integer)
    image_url: Mapped[str] = mapped_column(String(300), nullable=True)
    evolves_from: Mapped[int] = mapped_column(Integer, nullable=True)  # numero du Pokemon d'avant
    chain_id: Mapped[int] = mapped_column(Integer, nullable=True)  # meme chaine = meme famille d'evolution
    # Comment on l'obtient depuis le Pokemon d'avant : "stone", "level,trade"... ; NULL = pas encore importe
    evolution_methods: Mapped[str] = mapped_column(String(60), nullable=True)
    # La meme chose en clair, pour le Pokedex : "Niveau 16", "Pierre Eau" ; NULL = pas encore importe
    evolution_details: Mapped[str] = mapped_column(String(200), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime)


class QuizRound(Base):
    """
    Une partie de quiz Pokemon d'une personne du foyer : question, reponse cachee, indices et erreurs (state, JSON).
    Les scores par personne et par mode sont la somme des points des parties terminees.
    """

    __tablename__ = "quiz_round"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_id: Mapped[int] = mapped_column(Integer, index=True)
    mode: Mapped[str] = mapped_column(String(20), index=True)
    state: Mapped[str] = mapped_column(Text)
    points: Mapped[int] = mapped_column(Integer, default=0)
    finished: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)


class FonPhraseCorrection(Base):
    """
    Correction d'une phrase de lecon par une locutrice native (fon) : francais et/ou fon corriges, qui remplacent
    le texte d'app/learning/content a l'affichage et dans l'exercice, et son enregistrement audio (fichier dans
    FON_AUDIO_DIR, audio_path = nom du fichier). Une ligne par phrase (catalog.phrase_key), remplacee a chaque envoi.
    """

    __tablename__ = "fon_phrase_correction"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    phrase_key: Mapped[str] = mapped_column(String(200), unique=True)
    fr: Mapped[str] = mapped_column(String(200), nullable=True)
    target: Mapped[str] = mapped_column(String(200), nullable=True)
    audio_path: Mapped[str] = mapped_column(String(300), nullable=True)
    audio_type: Mapped[str] = mapped_column(String(50), nullable=True)
    corrected_at: Mapped[datetime] = mapped_column(DateTime)


class LearningProgress(Base):
    """
    Progression d'une personne du foyer sur une lecon d'apprentissage (app/learning) : meilleur score,
    dernier score et nombre d'essais. Une lecon est reussie a partir de 70 % (engine.PASS_PERCENT).
    """

    __tablename__ = "learning_progress"
    __table_args__ = (UniqueConstraint("person_id", "subject", "lesson"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_id: Mapped[int] = mapped_column(Integer, index=True)
    subject: Mapped[str] = mapped_column(String(30))
    lesson: Mapped[str] = mapped_column(String(60))
    best_score: Mapped[int] = mapped_column(Integer, default=0)
    last_score: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    passed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class Book(Base):
    """
    Un livre du foyer, partage par tous ; couverture trouvee sur Open Library a l'ajout si possible
    (ol_key = cle de l'oeuvre, ex. /works/OL45804W), sinon saisie a la main ou absente.
    """

    __tablename__ = "book"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    author: Mapped[str] = mapped_column(String(200), nullable=True)
    cover_url: Mapped[str] = mapped_column(String(500), nullable=True)
    ol_key: Mapped[str] = mapped_column(String(40), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class PersonBook(Base):
    """Le statut d'une personne du foyer pour un livre : A_LIRE, EN_COURS ou LU, note sur 10."""

    __tablename__ = "person_book"
    __table_args__ = (UniqueConstraint("person_id", "book_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    person_id: Mapped[int] = mapped_column(Integer, index=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("book.id"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    rating: Mapped[int] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class SurprisePick(Base):
    """
    Idee "Surprise-moi" retenue (bouton "C'est parti !") : recettes-frigo ne garde pas ce qui a ete
    cuisine, alors une recette retenue n'est plus proposee pendant quelques semaines.
    """

    __tablename__ = "surprise_pick"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(60), index=True)  # ex. recette:perso:3, titre:12, activite:4
    label: Mapped[str] = mapped_column(String(300))
    picked_at: Mapped[datetime] = mapped_column(DateTime)


class JobOffer(Base):
    """
    Une offre de la recherche d'emploi, recopiee d'un des Google Sheets (lecture seule, maintenus ailleurs). Cle : le
    lien de l'offre, une seule ligne par lien (search_date : la premiere recherche qui l'a trouvee). local_status /
    local_notes sont propres a l'appli : jamais ecrases par la synchro, jamais ecrits dans les Sheets.
    """

    __tablename__ = "job_offer"
    __table_args__ = (UniqueConstraint("source_key", "search_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Lien de l'offre (ou "titre | entreprise" si la ligne n'a pas de lien) : avec la date, identifie la ligne.
    source_key: Mapped[str] = mapped_column(String(600))
    search_date: Mapped[str] = mapped_column(String(30))
    job_title: Mapped[str] = mapped_column(String(300), nullable=True)
    company: Mapped[str] = mapped_column(String(200), nullable=True)
    platform: Mapped[str] = mapped_column(String(100), nullable=True)
    link: Mapped[str] = mapped_column(String(600), nullable=True)
    location: Mapped[str] = mapped_column(String(300), nullable=True)
    mission: Mapped[str] = mapped_column(Text, nullable=True)
    contract: Mapped[str] = mapped_column(String(100), nullable=True)
    address: Mapped[str] = mapped_column(String(300), nullable=True)
    contact_email: Mapped[str] = mapped_column(String(200), nullable=True)
    contact_phone: Mapped[str] = mapped_column(String(50), nullable=True)
    applied_date: Mapped[str] = mapped_column(String(30), nullable=True)
    sheet_status: Mapped[str] = mapped_column(String(100), nullable=True)
    sheet_notes: Mapped[str] = mapped_column(Text, nullable=True)
    local_status: Mapped[str] = mapped_column(String(30), nullable=True)
    local_notes: Mapped[str] = mapped_column(Text, nullable=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime)
    # Recherche d'origine : "qse" ou "autre" (autre secteur : admin, accueil, logistique)
    origin: Mapped[str] = mapped_column(String(20), nullable=True)
    salary: Mapped[str] = mapped_column(String(200), nullable=True)
    schedule: Mapped[str] = mapped_column(String(200), nullable=True)
    # Les colonnes du Sheet sans champ dedie, gardees telles quelles : {"nom de colonne": "valeur"} (JSON)
    extra: Mapped[str] = mapped_column(Text, nullable=True)


class ChildSound(Base):
    """
    Un son etudie par l'enfant (parcours personnalise d'Apprendre) : graphie, syllabes, mots et phrases qui
    l'utilisent. Ajoute depuis la page au fil de l'ecole ; l'ordre d'ajout est l'ordre d'apprentissage.
    Listes stockees une valeur par ligne.
    """

    __tablename__ = "child_sound"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    grapheme: Mapped[str] = mapped_column(String(20), unique=True)
    syllables: Mapped[str] = mapped_column(Text, default="")
    words: Mapped[str] = mapped_column(Text, default="")
    sentences: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime)


class ChildAttempt(Base):
    """Une reponse de l'enfant a un exercice du parcours personnalise (sert au suivi et a l'adaptation)."""

    __tablename__ = "child_attempt"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject: Mapped[str] = mapped_column(String(20))  # francais, maths
    kind: Mapped[str] = mapped_column(String(30))
    item: Mapped[str] = mapped_column(String(300))  # syllabe, mot, phrase ou nombre travaille
    given: Mapped[str] = mapped_column(String(300), default="")
    correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    # Seance du jour dont fait partie l'exercice (vide : entrainement libre).
    session_id: Mapped[int] = mapped_column(Integer, nullable=True)
    # Temps de reponse ; vide si la mesure n'a pas de sens (page quittee, modele ecoute avant de lire...).
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=True)


class ChildSession(Base):
    """Une seance structuree de l'enfant : ses exercices (JSON, dans l'ordre) et ou elle en est, pour reprendre."""

    __tablename__ = "child_session"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    content: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, default=0)  # exercices deja faits
    created_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)


class ChildAdventure(Base):
    """La partie de l'enfant dans une histoire (une par histoire), gardee pour reprendre plus tard."""

    __tablename__ = "child_adventure"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    story: Mapped[str] = mapped_column(String(100), unique=True)  # nom du fichier, sans .json
    stats: Mapped[str] = mapped_column(Text)  # points par caracteristique (JSON)
    node: Mapped[str] = mapped_column(String(100))
    last: Mapped[str] = mapped_column(Text, nullable=True)  # resultat du dernier choix (JSON)
    reading: Mapped[str] = mapped_column(String(300), nullable=True)  # phrase a lire dans ce chapitre
    updated_at: Mapped[datetime] = mapped_column(DateTime)
    finished_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)


class GmailAccount(Base):
    """
    Le compte Gmail connecte (un seul : id 1). Le refresh token est garde ici, jamais ecrit dans les journaux ;
    last_error : l'autorisation a expire ou a ete retiree (il faut reconnecter).
    """

    __tablename__ = "gmail_account"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(200), nullable=True)
    refresh_token: Mapped[str] = mapped_column(Text)
    connected_at: Mapped[datetime] = mapped_column(DateTime)
    last_error: Mapped[str] = mapped_column(String(300), nullable=True)
    scopes: Mapped[str] = mapped_column(Text, nullable=True)  # autorisations accordees (gmail, drive), separees par " "


class GmailMail(Base):
    """
    Un mail deja vu par le tri (il n'est jamais retraite). status : AUTO (classe par l'IA), ATTENTE (a valider),
    VALIDE (etiquette choisie a la main), LAISSE (laisse tel quel dans la boite de reception).
    suggestions : propositions de l'IA en JSON (liste de noms d'etiquettes).
    """

    __tablename__ = "gmail_mail"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[str] = mapped_column(String(40), unique=True)
    thread_id: Mapped[str] = mapped_column(String(40), nullable=True)
    sender: Mapped[str] = mapped_column(String(300))
    sender_email: Mapped[str] = mapped_column(String(200), index=True)
    subject: Mapped[str] = mapped_column(String(500))
    snippet: Mapped[str] = mapped_column(Text)
    received_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(10), index=True)
    label: Mapped[str] = mapped_column(String(200), nullable=True)
    # L'etiquette a ete creee pour ce mail (resume du brief : "nouvelles etiquettes").
    label_created: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[int] = mapped_column(Integer, nullable=True)
    suggestions: Mapped[str] = mapped_column(Text, default="[]")
    # Pourquoi le mail attend une validation (confiance trop basse, desaccord avec un choix manuel...).
    reason: Mapped[str] = mapped_column(String(300), nullable=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime)
    classified_at: Mapped[datetime] = mapped_column(DateTime, nullable=True, index=True)


class AcProgress(Base):
    """Un element coche d'une checklist Assassin's Creed (mission, sequence, collectible), commun au foyer."""

    __tablename__ = "ac_progress"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)  # "<id du jeu>/<id de l'element>"
    done_at: Mapped[datetime] = mapped_column(DateTime)


class AcCounter(Base):
    """Un compteur Assassin's Creed (collectibles d'un type dans une province...), commun au foyer."""

    __tablename__ = "ac_counter"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)  # "<jeu>/<section>/<compteur>/<zone>"
    count: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)  # saisi a la main (inconnu : vide)
    updated_at: Mapped[datetime] = mapped_column(DateTime)
