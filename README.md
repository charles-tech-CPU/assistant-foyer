# assistant-foyer

Assistant personnel du foyer : un **brief quotidien** prêt vers 6h, accessible depuis une tuile du portail-foyer. Backend Python (FastAPI, SQLite), frontend Vue 3.

## Ce que contient le brief

| Section | Source |
|---|---|
| Agenda du jour (rendez-vous restants) | calendrier-foyer `GET /api/events` |
| Sport | règle fixe : 18h30 en semaine, le matin le week-end (`SPORT_*`) |
| Devoirs de l'enfant (en retard, aujourd'hui, demain) | saisis dans l'appli (page **Devoirs**) |
| Résultats à checker | foot-results et lol-results (équipes suivies), tennis-results (joueurs favoris des tournois en cours) |
| Caméra (hier) | camera-foyer `GET /api/videos/{date}/timeline` (assemblée à 00:15) |
| À regarder ce soir | une suggestion par jour tirée de la liste (page **À regarder**) |

Chaque section est construite indépendamment : si une appli ne répond pas, sa section l'indique et le reste du brief est quand même préparé. Le brief est préparé chaque matin à `BRIEF_TIME` (05:45 par défaut) ; le bouton **Actualiser** en refait un avec les données du moment.

À venir : résumé des mails importants (Gmail, lecture seule), puis un petit modèle de langage local (Ollama) pour rédiger le brief et répondre dans un chat.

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
| `CORS_ALLOWED_ORIGINS` | dev 5181 + `https://serveur-foyer.tail0af124.ts.net:8288` | origines du frontend |
| `CALENDAR_URL`, `CAMERA_URL`, `FOOTBALL_URL`, `TENNIS_URL`, `LOL_URL` | `http://localhost:808x` | API des autres applis (en prod : adresses du réseau Docker) |
| `BRIEF_TIME` | `05:45` | heure de préparation du brief |
| `SPORT_WEEKDAY_TIME`, `SPORT_WEEKEND_LABEL` | `18:30`, `le matin` | règle du sport |
| `FOOTBALL_TEAMS`, `LOL_TEAMS` | `Lyon,Paris Saint-Germain,Real Madrid` / `Karmine Corp,Fnatic` | équipes suivies (noms exacts des applis) |
| `CHILD_NAME` | (vide) | prénom affiché dans le brief pour les devoirs, à définir sur le serveur |

## Déploiement

- Backend : `backend/Dockerfile` (port 8088, volume `/data` pour la base).
- Frontend : `frontend/Dockerfile` (nginx, port 80).
- Accès **uniquement via Tailscale** (HTTPS) : backend 8388, frontend 8288 (ports à confirmer avec le `docker-compose.yml` du serveur), pas de port HTTP publié sur le réseau local.
