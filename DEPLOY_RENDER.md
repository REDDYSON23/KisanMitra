# Deploy KisanMitra on Render from GitHub

This repository now supports **one Docker web service**, serving React and FastAPI from the same HTTPS origin. No frontend API URL is needed. The root Dockerfile builds React, installs Python dependencies, runs Alembic migrations and binds Uvicorn to Render's PORT.

## Existing service
1. In Render, open your existing KisanMitra web service. Connect the repository/branch containing this release, after reviewing the PR.
2. Use Docker runtime, repository root as root directory, and `./Dockerfile` as Dockerfile path (not `backend/Dockerfile`). Alternatively create a Blueprint using `render.yaml`.
3. Set health check path `/health`. Keep `VITE_API_BASE_URL` empty. The service's public URL opens the farmer workspace; `/docs` opens API docs.
4. Enable automatic deploy only after GitHub CI passes. Check startup logs and verify register/login, farm creation and forecast requests on your deployment.

## Storage and free tier
The included Blueprint uses a free service with **ephemeral** SQLite storage. This is for testing only: accounts, farms, alerts and observations can be lost on restart/redeploy. For persistence, use a Render plan supporting a persistent disk mounted at `/var/data` and set:
- `DATABASE_URL=sqlite:////var/data/kisanmitra.db`
- `FARM_DB_PATH=/var/data/farms.sqlite3`

Use one instance with SQLite. Schedule backups of both DBs and test restoration. No real credentials are committed. The existing PostGIS observation schema remains available for a separate managed DB; account storage currently uses SQLite and requires redesign before horizontal scaling.

## Weather data
The farmer forecast endpoint uses Open-Meteo for non-commercial eligible usage; review provider terms and quotas before production/commercial use. Radar, lightning and satellite adapters require authorized canonical JSON feeds configured with the existing environment variables. Do not enable private provider endpoints on a public deployment. No provider feeds are simulated by the farmer workspace.

## Local development
```sh
npm ci
npm run dev
# separate terminal
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

For Docker: `docker build -t kisanmitra . && docker run --rm -p 8000:8000 -v kisanmitra-data:/app/data kisanmitra`.

## Scientific and launch limitations
- The 24-hour forecast is a provider model forecast, **not** proprietary trained AI.
- Forecast planning flags are heuristics, checked manually on saved farms. They are not official warnings, notifications, or verified agronomic recommendations.
- Radar echo clustering, motion tracking and 15/30-minute extrapolation are implemented for canonical radar samples. An authorized live radar feed and independent validation are required.
- The bundled Hyderabad-area ridge rainfall model was trained on real ERA5 reanalysis data with held-out 2025 metrics and persistence/climatology comparators. Operational accuracy is not established. See [RAINFALL_RADAR.md](RAINFALL_RADAR.md) for reproduction, limitations and radar feed configuration.
- Farmer workspace labels support English/Telugu/Hindi; forecast notes, errors and legacy scientific pages remain English.
- Account passwords are scrypt-hashed, tokens are random, hashed server-side, expiring, and revocable. HTTPS, rate-limit tuning, independent security review, account recovery, email verification, user deletion, monitoring and backups are required before public launch.
- Market prices and official warning delivery, mobile-native/background push, satellite imagery and scientifically validated AI still need additional data and development.

### Optional free US radar research feed
For the research demo only, set `RADAR_PROVIDER=iem_nexrad_research`,
`IEM_RADAR_BOUNDS=37.0,38.2,-86.0,-84.8` and
`INGEST_RADAR_INTERVAL_SECONDS=300` in Render. No radar key is needed.
This is US-only NEXRAD/IEM coverage; keep it disabled for India. The
Indian deployment can use an authorized canonical `RADAR_API_URL` as before.
Free Render instances sleep and lose local data, so continuous radar
collection or reliable alerts are not supported on the free tier alone.
See [RAINFALL_RADAR.md](RAINFALL_RADAR.md).
