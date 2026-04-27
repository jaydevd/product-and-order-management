import os
from urllib.parse import quote, urlsplit, urlunsplit

from django.conf import settings


def get_sqlalchemy_database_uri() -> str:
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return normalize_sqlalchemy_database_uri(database_url)

    database_config = settings.DATABASES["default"]
    engine = database_config.get("ENGINE", "")
    if engine == "django.db.backends.sqlite3":
        return f"sqlite:///{database_config['NAME']}"

    if engine in {"django.db.backends.postgresql", "django.db.backends.postgis"}:
        user = quote(str(database_config.get("USER", "")))
        password = quote(str(database_config.get("PASSWORD", "")))
        host = database_config.get("HOST") or "localhost"
        port = database_config.get("PORT") or "5432"
        name = quote(str(database_config.get("NAME", "")))
        auth = f"{user}:{password}@" if user or password else ""
        return f"postgresql+psycopg2://{auth}{host}:{port}/{name}"

    raise ValueError(f"Unsupported database engine for SQL agent: {engine}")


def normalize_sqlalchemy_database_uri(database_url: str) -> str:
    parsed = urlsplit(database_url)
    if parsed.scheme in {"postgres", "postgresql"}:
        return urlunsplit(
            (
                "postgresql+psycopg2",
                parsed.netloc,
                parsed.path,
                parsed.query,
                parsed.fragment,
            )
        )
    return database_url
