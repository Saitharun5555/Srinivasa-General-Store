# Backend

For local development and production setup, follow the repository [README](../README.md).

Production uses PostgreSQL, requires a valid `backend/.env` (or equivalent environment variables), and must be migrated with `python -m alembic upgrade head` before starting Uvicorn. Do not use `--reload` or multiple API workers in production; the scheduled order jobs run in-process.
