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

## GPS, manual search and hourly market data
- Browser GPS requests permission on entry; choose a place by name if denied. The location is shared by weather and research pages. A coarse GPS area name is attempted via Nominatim (OpenStreetMap attribution, rate-limited and cached; disable with REVERSE_GEOCODING=disabled). GPS coordinates are not saved unless a farm is explicitly saved.
- Manual search uses Open-Meteo/GeoNames. Farm forecasts transparently fall back to MET Norway Locationforecast when Open-Meteo fails; individual records identify the actual provider. Respect both providers' published terms. The trained rainfall model cannot substitute MET forecast data for its required model input.
- Market Prices follows the official data.gov.in dataset's own public download link hourly; validated published records are cached locally, with arrival dates, provenance, stale status, state/district/crop filters and CSV export. The source publishes daily, not hourly trades. No sample prices or credential are bundled. Optional DATA_GOV_IN_API_KEY enables the registered API, with MARKET_STATES (default Telangana,Andhra Pradesh) controlling scheduled state filters. Public download can cover all states present in the file.
- Free Render instances may sleep or restart and lose local SQLite files, including accounts and market cache. Checks resume on wake. For continuous hourly background checks and durable accounts, use always-on compute and persistent storage; the free demonstration cannot guarantee 24/7 refresh.
- Radar, NWP source-specific failures, official alerts and independent model validation remain separate from general model weather forecasts.

- If the public source is unavailable on a new server, the bundled verified 28 December 2026 Telangana and Andhra Pradesh snapshot is labeled cached, not live; original fetch time and arrival dates remain visible. Hourly refresh still attempts the official source. Configure a registered data.gov.in API key if the public endpoint is consistently inaccessible from hosting.

## Farmer-first navigation and data readiness
- Daily farming pages have independent forecast, crop, irrigation, market, saved-farm and report workflows. Specialist sources are grouped separately; their connection states do not imply a weather hazard or its absence.
- Forecast requests are shared in memory for 10 minutes by location and crop; a failed refresh retains the prior result with an explicit retrieval timestamp. Login/register rate limits remain separate from forecast/search limits.
- GFS metadata uses the provider’s verified ncep_gfs013 model-update endpoint. Provider-reported model initialization is not independently verified for each point.
- Regional radar, satellite and lightning providers remain optional external integrations. Public IMD links are direct alternatives, not data feeds.
