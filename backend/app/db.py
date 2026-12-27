"""Connexion SQLite (SQLAlchemy) : une session par requete, tables creees au demarrage."""

from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def init_engine(url: str) -> Engine:
    """(Re)cree le moteur ; les tests s'en servent pour une base en memoire."""
    global _engine, _session_factory
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    if url in ("sqlite://", "sqlite:///:memory:"):
        from sqlalchemy.pool import StaticPool

        _engine = create_engine(url, connect_args=connect_args, poolclass=StaticPool)
    else:
        _engine = create_engine(url, connect_args=connect_args)
    _session_factory = sessionmaker(bind=_engine, expire_on_commit=False)
    from app import models  # noqa: F401  (enregistre les tables)

    Base.metadata.create_all(_engine)
    _add_missing_columns(_engine)
    return _engine


def _add_missing_columns(engine: Engine) -> None:
    """create_all ne modifie pas une table existante : ajoute les colonnes apparues depuis."""
    columns = {c["name"] for c in inspect(engine).get_columns("brief")}
    if "intro" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE brief ADD COLUMN intro TEXT"))
    if "data" not in {c["name"] for c in inspect(engine).get_columns("chat_message")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE chat_message ADD COLUMN data TEXT"))
    if "family" not in {c["name"] for c in inspect(engine).get_columns("discover_swipe")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE discover_swipe ADD COLUMN family VARCHAR(100)"))
    attempt_columns = {c["name"] for c in inspect(engine).get_columns("child_attempt")}
    for column in ("session_id", "duration_ms"):
        if column not in attempt_columns:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE child_attempt ADD COLUMN {column} INTEGER"))
    if "abandoned" not in {c["name"] for c in inspect(engine).get_columns("person_title")}:
        _migrate_series_states(engine)
    if "evolution_methods" not in {c["name"] for c in inspect(engine).get_columns("pokemon")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE pokemon ADD COLUMN evolution_methods VARCHAR(60)"))
    if "evolution_details" not in {c["name"] for c in inspect(engine).get_columns("pokemon")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE pokemon ADD COLUMN evolution_details VARCHAR(200)"))
    if "scopes" not in {c["name"] for c in inspect(engine).get_columns("gmail_account")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE gmail_account ADD COLUMN scopes TEXT"))
    offer_columns = {c["name"] for c in inspect(engine).get_columns("job_offer")}
    for column, kind in (("origin", "VARCHAR(20)"), ("salary", "VARCHAR(200)"), ("schedule", "VARCHAR(200)")):
        if column not in offer_columns:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE job_offer ADD COLUMN {column} {kind}"))
    if "extra" not in offer_columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE job_offer ADD COLUMN extra TEXT"))
            # Avant les deux recherches, il n'y avait que le Sheet QSE ; statut renomme dans la liste a six statuts.
            conn.execute(text("UPDATE job_offer SET origin = 'qse' WHERE origin IS NULL"))
            conn.execute(
                text("UPDATE job_offer SET local_status = 'candidaté' WHERE local_status = 'candidature envoyée'")
            )
    # Le defilement des films (film_swipe) est devenu "Decouvrir" pour films, series et jeux.
    if inspect(engine).has_table("film_swipe"):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT OR IGNORE INTO discover_swipe (person_id, kind, external_id, seen, related, created_at) "
                    "SELECT person_id, 'FILM', tmdb_id, seen, related, created_at FROM film_swipe"
                )
            )
            conn.execute(text("DROP TABLE film_swipe"))


def _migrate_series_states(engine: Engine) -> None:
    """
    Une seule fois (a l'ajout de la colonne "abandoned") : les series etaient "archivees" pour deux raisons.
    Vue et archivee = terminee (statut TERMINE) ; archivee sans etre vue = abandonnee (drapeau "abandoned").
    "archived" ne sert plus aux series ; leur etat est ensuite recalcule au demarrage (library.reclassify_all).
    """
    series = "AND title_id IN (SELECT id FROM title WHERE kind = 'SERIE')"
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE person_title ADD COLUMN abandoned BOOLEAN NOT NULL DEFAULT 0"))
        conn.execute(text(f"UPDATE person_title SET abandoned = 1 WHERE archived = 1 AND status != 'VU' {series}"))
        conn.execute(text(f"UPDATE person_title SET status = 'TERMINE' WHERE archived = 1 AND status = 'VU' {series}"))
        conn.execute(text(f"UPDATE person_title SET archived = 0 WHERE 1 = 1 {series}"))


def new_session() -> Session:
    if _session_factory is None:
        raise RuntimeError("Base non initialisee : appeler init_engine()")
    return _session_factory()


def get_session() -> Iterator[Session]:
    session = new_session()
    try:
        yield session
    finally:
        session.close()
