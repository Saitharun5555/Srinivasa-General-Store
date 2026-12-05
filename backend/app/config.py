import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return "postgresql+psycopg://" + database_url.removeprefix("postgres://")
    if database_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + database_url.removeprefix("postgresql://")
    return database_url


APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
IS_PRODUCTION = APP_ENV == "production"
DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL", "sqlite:///./srinivasa.db"))
JWT_SECRET = os.getenv("JWT_SECRET", "development-only-secret")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "720"))
INITIAL_ADMIN_NAME = os.getenv("INITIAL_ADMIN_NAME", "Store Admin")
INITIAL_ADMIN_PHONE = os.getenv("INITIAL_ADMIN_PHONE", "9999999999")
DEFAULT_ADMIN_PASSWORD = "ChangeMe123!"
INITIAL_ADMIN_PASSWORD = os.getenv("INITIAL_ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD)
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))

_development_origins = "http://localhost:5173,http://127.0.0.1:5173"
CORS_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", _development_origins).split(",")
    if origin.strip()
]


def validate_production_config():
    if not IS_PRODUCTION:
        return

    errors = []
    if (
        len(JWT_SECRET) < 32
        or JWT_SECRET == "development-only-secret"
        or "replace" in JWT_SECRET.lower()
        or "change-this" in JWT_SECRET.lower()
    ):
        errors.append("JWT_SECRET must be at least 32 characters and not a development default")
    if not DATABASE_URL.startswith("postgresql+psycopg://"):
        errors.append("DATABASE_URL must use PostgreSQL with the psycopg driver")
    if "replace-" in DATABASE_URL.lower():
        errors.append("DATABASE_URL still contains an example placeholder")
    if (
        not CORS_ORIGINS
        or any(
            not origin.startswith("https://")
            or ".example" in origin
            or "localhost" in origin
            or "127.0.0.1" in origin
            for origin in CORS_ORIGINS
        )
    ):
        errors.append("CORS_ORIGINS must contain the public HTTPS frontend origin")
    if JWT_ALGORITHM != "HS256":
        errors.append("JWT_ALGORITHM must be HS256")
    if ACCESS_TOKEN_MINUTES < 5 or ACCESS_TOKEN_MINUTES > 1440:
        errors.append("ACCESS_TOKEN_MINUTES must be between 5 and 1440")
    if errors:
        raise RuntimeError("Invalid production configuration: " + "; ".join(errors))
