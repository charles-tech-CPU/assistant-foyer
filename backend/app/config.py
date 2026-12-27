"""Reglages de l'assistant, lus dans les variables d'environnement (valeurs par defaut pour le dev)."""

from functools import lru_cache
from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Base SQLite (devoirs, liste a regarder, briefs) : un fichier dans un volume Docker en prod.
    database_url: str = "sqlite:///./assistant.db"
    timezone: str = "Europe/Paris"

    # Origines autorisees a appeler l'API (frontend), separees par des virgules.
    cors_allowed_origins: str = "http://localhost:5181,https://serveur-foyer.tail0af124.ts.net:8289"

    # API des autres applis du foyer (en prod : adresses internes au reseau Docker).
    calendar_url: str = "http://localhost:8084"
    camera_url: str = "http://localhost:8086"
    football_url: str = "http://localhost:8081"
    tennis_url: str = "http://localhost:8082"
    lol_url: str = "http://localhost:8080"
    # recettes-frigo : API (recettes perso et favoris pour "Surprise-moi") et adresse de l'appli (liens).
    recipes_url: str = "http://localhost:8085"
    recipes_app_url: str = "https://serveur-foyer.tail0af124.ts.net:8287"
    # Open Library (livres : recherche et couvertures), gratuite et sans cle.
    openlibrary_url: str = "https://openlibrary.org"
    # budget-foyer (objectifs d'epargne voyage, alertes) ; vide = pas de section Budget dans le brief.
    budget_url: str = ""
    # Plafond des depenses du mois, toutes categories confondues, en euros (alerte dans le brief) ; 0 = pas de plafond.
    budget_monthly_cap: float = 3000
    http_timeout_seconds: float = 10.0

    # Brief du matin : heure de preparation (il doit etre pret vers 6h).
    brief_time: str = "05:45"

    # Sport : creneau fixe en semaine, le matin le week-end.
    sport_weekday_time: str = "18:30"
    sport_weekend_label: str = "le matin"

    # Equipes suivies (noms tels qu'ils apparaissent dans foot-results et lol-results).
    football_teams: str = "Lyon,Paris Saint-Germain,Real Madrid"
    lol_teams: str = "Karmine Corp,Fnatic"

    # Prenom affiche pour les devoirs (defini sur le serveur, jamais dans le depot public).
    child_name: str = ""

    # Modele de langage local (Ollama) : intro du brief et chat. URL vide = fonctions IA desactivees.
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "gemma3:4b"
    # Sur le CPU du serveur (~8 tokens/s), une reponse moyenne prend environ 1 minute.
    ollama_timeout_seconds: float = 180.0

    # Series et films (TMDB) et jeux video (IGDB) : comptes gratuits, vides = recherche desactivee.
    # TMDB accepte la cle "API" (v3) ou le jeton de lecture (v4, commence par "eyJ").
    tmdb_api_key: str = ""
    tmdb_language: str = "fr-FR"
    # Pays pour la disponibilite sur les plateformes (Netflix, Prime...).
    tmdb_region: str = "FR"
    # IGDB : application Twitch (dev.twitch.tv), jeton obtenu par le serveur (OAuth2 client credentials).
    igdb_client_id: str = ""
    igdb_client_secret: str = ""
    # Spotify (recherche musicale du chat) : application developer.spotify.com, flux "client credentials" ;
    # vides = recherche musicale desactivee. Le marche sert aux titres disponibles dans ce pays.
    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_market: str = "FR"
    # Les fiches sont relues chez TMDB/IGDB quand elles ont plus de N jours (prochain episode, plateformes).
    media_refresh_days: int = 7
    # Heure de la relecture automatique des fiches suivies (series : chaque jour), avant le brief.
    media_refresh_time: str = "05:00"

    # Recherche d'emploi (onglet /emploi) : les deux Google Sheets des recherches automatiques, lus toutes les N heures
    # (et a l'ouverture de la page) via l'API Drive, avec l'autorisation Gmail : pour chaque titre exact, le plus
    # recemment modifie. Titre vide = recherche ignoree. Sans Drive autorise, JOBSEARCH_SHEET_URL (Sheet QSE publie en
    # CSV) sert encore. Le CV est range dans JOBSEARCH_DIR (vide : dossier de la base).
    jobsearch_qse_title: str = "Recherche emploi"
    jobsearch_other_title: str = "Recherche emploi - autre secteur"
    jobsearch_sheet_url: str = ""
    jobsearch_refresh_hours: float = 6.0
    jobsearch_dir: str = ""
    # Prenom affiche sur la page (defini sur le serveur, jamais dans le depot public).
    jobsearch_person_name: str = ""

    # Apprentissage du fon : enregistrements audio des corrections (vide : dossier de la base, /data en prod).
    fon_audio_dir: str = ""
    # Histoires de l'aventure de l'enfant, hors du depot (vide : sous-dossier "adventures" a cote de la base).
    adventures_dir: str = ""
    # Fresque chronologique Assassin's Creed (texte personnel, hors du depot) : chemin du fichier JSON
    # (vide : fresque/fresque.json a cote de la base, /data en prod).
    ac_fresque_file: str = ""

    # Tri des mails Gmail (un seul compte, connecte depuis la page Mails) : application OAuth "Web" de Google Cloud.
    # Vides = fonctionnalite non configuree. L'adresse de retour doit etre declaree telle quelle chez Google.
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = ""
    # Tri du matin, avant le brief (le modele local met ~15-30 s par mail sur le CPU du serveur).
    gmail_sort_time: str = "05:15"
    gmail_max_per_run: int = 30
    # Confiance minimale (0-100, donnee par le modele) pour classer sans demander : etiquette existante / nouvelle.
    gmail_auto_confidence: int = 80
    gmail_auto_confidence_new_label: int = 90

    # Skill Alexa "assistant maison" (ajout au calendrier a la voix) : les requetes d'un autre skill sont refusees.
    # Personne (id de calendrier-foyer) dont Alexa change la liste films et series : la voix n'est pas reconnue.
    alexa_person_id: int = 1
    alexa_skill_id: str = "amzn1.ask.skill.f9a94c3d-df80-4cd1-ae7a-55758f5e61de"

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @staticmethod
    def split(value: str) -> list[str]:
        return [v.strip() for v in value.split(",") if v.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
