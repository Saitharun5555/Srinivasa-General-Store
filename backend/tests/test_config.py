import unittest
from unittest.mock import patch

from app import config


class ProductionConfigTests(unittest.TestCase):
    def test_normalizes_render_postgres_urls(self):
        self.assertEqual(
            config.normalize_database_url("postgresql://store:secret@db/store"),
            "postgresql+psycopg://store:secret@db/store",
        )
        self.assertEqual(
            config.normalize_database_url("postgres://store:secret@db/store"),
            "postgresql+psycopg://store:secret@db/store",
        )

    def test_accepts_valid_production_settings(self):
        with patch.multiple(
            config,
            IS_PRODUCTION=True,
            JWT_SECRET="s" * 64,
            DATABASE_URL="postgresql+psycopg://store:secret@db/store",
            CORS_ORIGINS=["https://store.srinivasa.in"],
            JWT_ALGORITHM="HS256",
            ACCESS_TOKEN_MINUTES=720,
        ):
            config.validate_production_config()

    def test_rejects_development_and_example_values(self):
        with patch.multiple(
            config,
            IS_PRODUCTION=True,
            JWT_SECRET="replace-with-at-least-32-random-characters",
            DATABASE_URL="postgresql+psycopg://store:replace-this-password@db/store",
            CORS_ORIGINS=["https://store.example.com"],
            JWT_ALGORITHM="HS256",
            ACCESS_TOKEN_MINUTES=720,
        ):
            with self.assertRaisesRegex(RuntimeError, "Invalid production configuration"):
                config.validate_production_config()


if __name__ == "__main__":
    unittest.main()
