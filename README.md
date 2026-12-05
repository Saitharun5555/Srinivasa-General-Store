# Srinivasa General Store

## Local development

Run the API from `backend`:

```powershell
python -m pip install -r requirements.txt
$env:APP_ENV = "development"
python -m uvicorn app.main:app --reload
```

In another terminal, run the frontend from `frontend`:

```powershell
npm ci
npm run dev
```

The development API uses SQLite and the frontend uses `http://localhost:8000` by default.

## Render demo deployment

The root `render.yaml` defines a demo deployment with a Render web service for the API, a static site for the frontend, and a PostgreSQL database. The API runs one worker and applies Alembic migrations when it starts.

1. Push this project to a GitHub repository, then in Render choose **New → Blueprint** and connect that repository.
2. Keep the service names in `render.yaml`. If Render shows different `onrender.com` URLs, set the API's `CORS_ORIGINS` to the frontend URL and the frontend's `VITE_API_URL` to the API URL, then redeploy both.
3. During Blueprint setup, provide a unique admin phone number and a unique password of at least 12 characters when prompted. Render generates the JWT secret.
4. Wait for the database, API, and static site to finish deploying. Check `https://srinivasa-store-demo-api.onrender.com/api/health`, then sign in at the static site's URL and add products in the admin panel. The database starts empty, so the first admin needs to create the catalog.

This is for a model/demo, not real customer data. Render's free API service can sleep while idle, uploaded images are lost when its filesystem resets, and the free PostgreSQL database expires after 30 days and does not include backups. The in-process delivery scheduler is also not dependable while the API is asleep. Check Render's current usage and pricing limits before deploying.

## Production deployment

The repository includes a single-server Linux deployment template. Before launch, provide a Linux host with Python, Node/npm, Caddy, and the PostgreSQL client; a PostgreSQL database; and a domain whose DNS points to that host. Caddy obtains and renews HTTPS certificates when ports 80 and 443 are reachable.

1. Place the project at `/opt/srinivasa`. Create the service account and persistent upload directory:

   ```sh
   sudo useradd --system --home-dir /opt/srinivasa --shell /usr/sbin/nologin srinivasa
   sudo install -d -o srinivasa -g srinivasa /var/lib/srinivasa/uploads /var/lib/srinivasa/venv
   ```

2. Copy `backend/.env.example` to `backend/.env` and replace every example value. Generate a JWT key with `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`. Set `APP_ENV=production`, a PostgreSQL `DATABASE_URL`, the actual site origin (for example `https://store.yourdomain.com`) in `CORS_ORIGINS`, a unique admin phone, a unique initial admin password of at least 12 characters, and `UPLOAD_DIR=/var/lib/srinivasa/uploads`. Never commit this file; restrict it to root and the service group:

   ```sh
   sudo chown root:srinivasa backend/.env
   sudo chmod 640 backend/.env
   ```

3. Install dependencies, run the schema migration, and build the frontend:

   ```sh
   cd /opt/srinivasa/backend
   sudo -u srinivasa python3 -m venv /var/lib/srinivasa/venv
   sudo -u srinivasa /var/lib/srinivasa/venv/bin/pip install -r requirements.txt
   sudo -u srinivasa /var/lib/srinivasa/venv/bin/python -m alembic upgrade head
   cd /opt/srinivasa/frontend
   npm ci
   npm run build
   ```

   The production app refuses weak/default JWT settings, example placeholders, a non-PostgreSQL database, and non-HTTPS CORS origins. It does not create database tables automatically. If there is no admin, it requires the configured phone and a non-example password. Keep one API process because order scheduling runs in-process.

4. Install the systemd and Caddy templates, replacing the example domain and paths:

   ```sh
   sudo cp /opt/srinivasa/deploy/srinivasa-api.service /etc/systemd/system/
   sudo install -d -m 700 /var/backups/srinivasa
   sudo cp /opt/srinivasa/deploy/srinivasa-backup.service /etc/systemd/system/
   sudo cp /opt/srinivasa/deploy/srinivasa-backup.timer /etc/systemd/system/
   sudo cp /opt/srinivasa/deploy/Caddyfile.example /etc/caddy/Caddyfile
   sudo systemctl daemon-reload
   sudo systemctl enable --now srinivasa-api
   sudo systemctl enable --now srinivasa-backup.timer
   sudo systemctl reload caddy
   ```

   The API binds only to localhost; Caddy serves the SPA and proxies `/api/` and `/uploads/`, terminating HTTPS. Open only ports 80 and 443 publicly. Configure host-level login/registration rate limits and log collection. The health endpoint checks database connectivity at `GET /api/health`.

The daily backup timer writes PostgreSQL dumps and upload archives under `/var/backups/srinivasa` with owner-only permissions. Configure encrypted off-host copies and a retention policy; test a full database and uploads restore before accepting orders. The first Alembic migration creates a new schema. Do not run it against the development SQLite database or an existing database without a reviewed backup and data-migration plan. UPI payment confirmation remains manual in the admin workflow.
