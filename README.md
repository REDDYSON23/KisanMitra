> **Farmer workspace release:** See [Render deployment and verification](DEPLOY_RENDER.md) for the unified Docker service, accounts, forecasts, saved farms, forecast planning checks and data limitations. The new default workspace no longer shows simulated weather values.

# KisanMitra AI

## Current weather workspace (December 2026)

KisanMitra provides a location-aware farm dashboard, provider model forecasts, animated recent radar playback, research-only echo association, NASA's curated severe-storm event paths, and direct IMD satellite imagery.

- `/storms`: four actual recent RainViewer radar composite frames at regional zoom 7, with a play/pause timeline, selected-location marker, approximate mapped coverage and experimental sampled echo-centroid association. The generation timestamp is **not** a radar scan timestamp. No future track, thunderstorm severity or safe-weather determination is inferred from the rendered composite.
- `/map` and `/radar`: location-aware recent radar imagery; the optional calibrated research fusion feed is separate.
- `/satellite`: IMD's published Asia-sector images and optional animations (loaded directly from the source, with the image's own observation timestamp). These are not parsed into calibrated measurements.
- `/lightning`: official IMD warning and Damini links plus local model weather context. Actual strike detections require an authorized feed; missing detections never imply safety.
- `/nwp`, `/nowcast`, `/analysis`: location-specific model forecasts and separate specialist/research records. The Hyderabad rainfall baseline is experimental, not operationally validated.
- `/crops`: animated crop illustrations, separate device/account farm records, field-specific forecasts and shortcuts to full weather and storm pages.

Public imagery uses [RainViewer's personal/educational API](https://www.rainviewer.com/api.html) with attribution; global curated events use [NASA EONET](https://eonet.gsfc.nasa.gov/). The new same-origin endpoints `GET /api/v1/weather-live/radar?latitude=...&longitude=...` and `GET /api/v1/weather-live/storms` validate provider payloads, limit upstream requests and bound caches; unavailable sources return an explicit error rather than sample data. Auto-checks run while the page is visible. The service is intended for small/non-commercial educational use; verify usage terms and uptime needs before scaling. For Indian calibrated radar, measured lightning, official warning integration and scientific validation, follow the access options below.

The remaining architecture details and provider-access survey below describe the earlier ingestion foundation; historical milestone statements about demo-only features do not describe this current release.


## Data architecture

```text
Provider registry
  ├─ weather observations
  ├─ radar observations
  ├─ satellite observations
  ├─ lightning observations
  └─ NWP observations
        ↓
Provider adapter → fetch → canonical Pydantic validation → quality checks → deduplicated database store
                                                                          ↓
                                                        API response + observation history
```

For fusion, canonical point observations are grouped into configurable UTC time windows and WGS84 latitude/longitude degree cells. Values and units are retained per source and field; missing source types are reported per cell and globally. The service does not interpolate, reproject, create radar mosaics, or imply that coarse degree cells are equal-area. Raw radar/satellite rasters require a product-specific parser before they can enter this canonical point-observation pipeline.

- `backend/app/providers/` contains provider interfaces, explicitly unconfigured adapters, a canonical HTTP JSON adapter, Open-Meteo weather forecasts and Open-Meteo-hosted NOAA GFS fields. The latter two map source JSON into canonical models; the remaining family adapters do not parse vendor binary formats.
- `GET /api/v1/sources/status` is side-effect free. A source becomes LIVE only after successful retrieval and at least one record passes the canonical Pydantic schema. Configured providers that fail retrieval or validation show ERROR; sources without configuration or coordinates show UNAVAILABLE.
- `backend/app/services/ingestion.py` normalizes timestamps to UTC (timezone-free provider timestamps are assumed UTC and reported), fills provider identity, checks coordinate ranges and required fields, removes duplicates within each fetched batch, and reports missing fields/rejections.
- `backend/app/database.py`, `backend/app/models.py`, and `backend/app/repositories.py` persist accepted canonical records and latest provider status. A unique source/fingerprint constraint deduplicates observations across runs. The API reports when storage is unavailable.
- The API lifespan starts a provider-specific poller. Interval values are bounded by each provider's declared minimum update interval; Open-Meteo's global forecast/GFS products are polled no faster than every six hours. Responses are cached between allowed updates, and API requests do not force another upstream request inside the interval. Failed responses use exponential scheduler backoff and remain ERROR/UNAVAILABLE rather than falling back to DEMO data.
- Local development defaults to SQLite (`./data/kisanmitra.db`), where point coordinates are stored as WKT text for portability. Docker Compose uses PostgreSQL/PostGIS with `geometry(Point,4326)` columns and GiST indexes for each typed observation table. Numeric coordinates and their indexes are kept in both modes. Health endpoints remain available if the database is unavailable.
- Alembic migration files are under `backend/alembic/`; startup creates missing tables for convenient development. Production schema changes should use migrations.
- `backend/app/schemas/observations.py` defines typed observation, source-status, coverage, and data-quality models.
- HTTP JSON adapters accept either a top-level list or an `observations`, `items`, or `data` list. Records must already use KisanMitra's canonical field names and units. Vendor-specific payloads need a provider-specific mapper/adapter; the generic adapter does not guess meanings or units.
- When a provider is absent or fails, the API returns an empty observation list with an unavailable/error status. It never substitutes example records. The separate frontend sample-grid fixture never enters the API or database.

## Install and run

Requires Node.js 20+ and Python 3.11+ (the project was also checked with Python 3.15).

Copy `.env.example` to `.env`. Leave provider URLs blank to use unavailable-source mode. Then install Python dependencies and start the API from the project root:

```powershell
Copy-Item .env.example .env
py -3.15 -m pip install -r backend/requirements.txt
py -3.15 -m uvicorn app.main:app --app-dir backend --reload --env-file .env
```

If your Python launcher uses another version, replace `py -3.15` with `python`.

In a second terminal, install frontend dependencies and start Vite:

```powershell
npm install
npm run dev
```

### Run from GitHub with Codespaces

This repository includes a `.devcontainer` configuration that installs Python and Node dependencies, starts FastAPI and Vite, and forwards both ports. On GitHub, open the repository, choose **Code → Codespaces → Create codespace on main**, and wait for setup. Open the forwarded **KisanMitra Dashboard** port (5173); port 8000 exposes the API and `/docs`. The Vite development proxy routes API requests through the dashboard origin, which works with Codespaces forwarded URLs. Codespaces availability and usage limits depend on your GitHub account.

This runs the development prototype inside a Codespace. GitHub Pages alone cannot run the FastAPI backend; a public production deployment needs a separate backend hosting service. Provider credentials are not included, and the sample weather/map layer remains **DEMO**.

The frontend reads `VITE_API_BASE_URL` from `.env` and defaults to `http://127.0.0.1:8000`. API keys are only read by the backend and are never returned by the API.

## Provider configuration

`DATABASE_URL` defaults to SQLite for local development; Compose overrides it to PostgreSQL/PostGIS. `INGEST_INTERVAL_SECONDS` is the fallback polling interval; provider-specific settings can override it, but never below provider metadata. The public Open-Meteo adapters require an explicit point because their API is point-query based. Coordinates are sent only when a user opts into provider sharing in the browser or the operator explicitly sets backend coordinates in `.env`.

| Source type | Environment variables |
| --- | --- |
| Surface weather / Open-Meteo forecast | `WEATHER_PROVIDER=open_meteo`, `OPEN_METEO_LATITUDE`, `OPEN_METEO_LONGITUDE`, `INGEST_WEATHER_INTERVAL_SECONDS` (minimum 21600 seconds for the global India model feed) |
| Radar | `RADAR_PROVIDER`, `RADAR_API_URL` (one endpoint) or `RADAR_API_URLS` (semicolon-separated endpoints), `RADAR_API_KEY`, `RADAR_COVERAGE_BOUNDS`, `RADAR_COVERAGE_DESCRIPTION` |
| Satellite | `SATELLITE_PROVIDER`, `SATELLITE_API_URL`, `SATELLITE_API_KEY`, `SATELLITE_COVERAGE_BOUNDS`, `SATELLITE_COVERAGE_DESCRIPTION` |
| Lightning | `LIGHTNING_PROVIDER`, `LIGHTNING_API_URL`, `LIGHTNING_API_KEY`, `LIGHTNING_COVERAGE_BOUNDS`, `LIGHTNING_COVERAGE_DESCRIPTION` |
| NWP / NOAA GFS through Open-Meteo | `NWP_PROVIDER=noaa_gfs_via_open_meteo`, `OPEN_METEO_LATITUDE`, `OPEN_METEO_LONGITUDE`, `INGEST_NWP_INTERVAL_SECONDS` (21600 seconds) |

For Open-Meteo, set `WEATHER_PROVIDER=open_meteo` and/or `NWP_PROVIDER=noaa_gfs_via_open_meteo`, then set a valid WGS84 point in `OPEN_METEO_LATITUDE` and `OPEN_METEO_LONGITUDE`. The free public service is limited to eligible non-commercial use (less than 10,000 calls/day) and requires CC BY attribution; commercial usage requires the appropriate plan. India uses global model products, whose documented update frequency is six hours. Weather output is model-derived forecast data, not a surface station observation. GFS is fetched via Open-Meteo, not from a direct NOAA NOMADS session. NWP records include GFS initialization and valid times when the official Open-Meteo model metadata is present and fresh.

Other custom HTTP endpoints must be accessible from the backend and return canonical JSON. Radar may use multiple endpoints separated by semicolons. Optional coverage bounds are four comma-separated numbers in `south,north,west,east` order. Provider credentials, licensing, access approval, and vendor-format mapping remain the operator's responsibility. The generic adapter sends an optional bearer token, uses a 10 second timeout, and caps responses at 10 MB.

To add a provider, subclass `ProviderAdapter`, declare `ProviderMetadata`, fetch the vendor payload, map it into the canonical observation fields with explicit units, then register it in `backend/app/providers/registry.py`. Add adapter tests using representative provider payloads with credentials removed. Do not treat connectivity alone as scientific validation.

## Data models and quality

The API schemas include `WeatherObservation`, `RadarObservation`, `SatelliteObservation`, `LightningObservation`, `NWPObservation`, `DataSourceStatus`, and `DataQualityReport`. All observations require latitude, longitude, timestamp, source, and a units map; coordinates are range-checked. Weather measurements and sensor-specific values are optional when a provider omits them. Radar/satellite/NWP records also require their identifying product/model/channel fields.

Each ingestion response includes provider status and a quality report with received, accepted, rejected, duplicate, missing-field, warning, and error details. Malformed records are rejected and logged/reported; they are not represented as valid observations.

## API endpoints

Interactive documentation is at `http://127.0.0.1:8000/docs`.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/v1/health` | API health and timestamp (`/health` remains as a compatibility alias) |
| `GET` | `/api/v1/sources` | Provider metadata and current source status |
| `GET` | `/api/v1/sources/status` | Side-effect-free connection and freshness status for all five source categories |
| `GET` | `/api/v1/observations/weather?latitude=17.385&longitude=78.4867` | Return cached or newly fetched model forecast records for the requested point (provider sharing is explicit in the browser) |
| `GET` | `/api/v1/observations/radar` | Fetch, validate, and return radar records |
| `GET` | `/api/v1/observations/satellite` | Fetch, validate, and return satellite records |
| `GET` | `/api/v1/observations/lightning` | Fetch, validate, and return lightning records |
| `GET` | `/api/v1/observations/nwp?latitude=17.385&longitude=78.4867` | Return cached or newly fetched GFS model records with run and forecast valid times |
| `GET` | `/api/v1/fusion?window_minutes=10&grid_size_degrees=0.25` | Align currently fetched canonical point records into UTC windows and degree cells; unavailable when all providers return no records |
| `GET` | Observation endpoints with `south`, `north`, `west`, `east`, `start`, `end`, `provider` | Filter fetched observations by bounding box, UTC time range, and provider name |
| `GET` | `/api/v1/observations/history/{source_type}?limit=100` | Read persisted records, newest first (limit 1–500) |
| `GET` | `/api/v1/status` | Compatibility status response |
| `GET` | `/api/v1/advisories` | Existing example farmer advisory (unverified demo) |
| `POST` | `/api/v1/nowcast` | Existing placeholder response; does not produce a forecast |

The dashboard reads source status and observation endpoints. The settings page supports permission-gated one-time browser geolocation, foreground-only position watching with user-selected intervals, manual village/mandal/district/state plus coordinate entry, locally saved farm points, location sharing consent, and clearing saved location data. The header's village text is not geocoded. Saved locations use browser local storage only after the user saves them; transient GPS fixes remain in memory. Browser location requests require HTTPS or localhost and a user permission grant. A user can use manual/saved locations without GPS.

The overview selects the nearest of three local synthetic sample-grid fixtures. Temperature, rainfall, thunderstorm, lightning, advisory, alert and map-storm examples are all marked DEMO and never enter the backend. Saved farm markers appear on the existing approximate illustrative map; this is not a production geographic basemap. Live radar imagery, real storm-cell boundaries, motion vectors, and geocoded village search are not implemented. The frontend does not contain a React Native/Expo application yet; Android Expo Location support is therefore not runnable or verified in this repository.

Apply schema migrations against the configured `DATABASE_URL` with:

```powershell
py -3.15 -m alembic -c backend/alembic.ini upgrade head
```

## Tests and build

Install backend test dependencies with `backend/requirements.txt`, then run:

```powershell
py -3.15 -m pytest backend/tests -q
npm run build
```

Tests cover provider adapter fixture parsing, model timestamp validation, location permission grant/denial/unavailable states, coordinate validation, foreground watch cleanup, saved-farm selection, API response modes, source status, UTC normalization, duplicate handling, history persistence, and fusion quality. Live network provider integration is not verified here because the environment could not resolve external hostnames.

## Potential data sources for India (investigated 30 October 2026)

These are documented integration candidates only. None has been connected or tested from this application. Websites and portals can expose browse/download access without providing a supported machine API; obtain authorization and confirm terms for the intended use before operational integration.

| Source | Products and access path | Authentication / restrictions / license | Update and resolution |
| --- | --- | --- | --- |
| IMD surface weather | The official [API reference](https://api.imd.gov.in/public/api_reference.html) documents `https://api.imd.gov.in/api/v1/current_wx`, `districtnowcast`, `stationnowcast`, and warning products. The [management portal](https://api.imd.gov.in/public/index.php) has account registration/login and API exploration. | Portal account/access credentials and actual API authorization must be confirmed. The reference describes endpoints and fields, but this project has not tested authentication, entitlement or reuse terms. | Product-specific; do not assume one cadence or resolution. |
| IMD Doppler Weather Radar | The API index lists a Radar Image API, while the dedicated [Radar Data Supply Portal guide](https://radarapi.imd.gov.in/Received_data/dsp_userguide.pdf) describes authenticated data requests through `radarapi.imd.gov.in` after Data Service Portal registration. IMD radar products include reflectivity/velocity/rainfall; the [forecasting SOP](https://mausam.imd.gov.in/imd_latest/contents/pdf/forecasting_sop.pdf) notes central feeds every 10 minutes and product formats such as NetCDF, BUFR and HDF5. | Radar portal credentials, terms and data redistribution access are required. The image endpoint/access route is not wired here and protected content is not scraped. | Source input every 10 minutes; coverage, resolution, cadence and permitted product access vary by radar/product. |
| MOSDAC / INSAT-3D | The [MOSDAC catalog](https://mosdac.gov.in/insat-3d-data-products) lists infrared, water-vapour, cloud and derived products. It publishes RSS availability feeds such as `https://mosdac.gov.in/3dimager.xml` and a [THREDDS catalog](https://www.mosdac.gov.in/thredds/catalog.html); no supported general observation API contract or usable open NRT raster endpoint was verified. | [Access policy](https://mosdac.gov.in/data-access-policy): anonymous access is limited to metadata/images/open data; registered general users get limited data at 3-day latency; registered privileged users get all data with NRT access. Automated product access/terms must be confirmed. | Product dependent; privileged access is NRT, general registered data has 3-day latency. Pixel and temporal resolution vary by instrument/product. |
| Lightning — ILDN | [Indian Lightning Detection Network data access](https://ildn.in/data.php) provides stroke/flash records, flat files and JSON, with scriptable web or SSH access; an almost-live stroke feed is described at about 3-minute latency. | Contact the network for access/custom API. Its site says data is free for non-commercial use and bulk data may incur media cost. Commercial use is not covered by the stated free terms. | Almost-live feed about 3 minutes; daily files and searchable individual events. Spatial precision/coverage depend on receiver geometry; no uniform grid resolution is stated. |
| Lightning — NRSC/Bhuvan | ISRO's [Earth observation services catalog](https://www.isro.gov.in/SpaceBasedEarthObservationServices.html) lists lightning occurrences for research/disaster support, with download by authorized users via Bhuvan credentials. NRSC describes daily Lightning ECV products and a Bhuvan near-real-time monitoring portal. | Authorized portal access is required for downloads; ISRO lists it as free for the specified product. Confirm actual download/API interface and terms for derived products. | NRSC lightning ECV daily product has been documented at about one-day latency; Bhuvan presents hourly and daily products. Product grids/resolution vary and must be checked in portal metadata. |
| ERA5 (historical/reanalysis NWP fields) | Copernicus [ERA5 hourly single levels](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels) is global GRIB (NetCDF4 experimental) via the Climate Data Store download API; selected ARCO Zarr access is also documented. Supports retrospective analysis, not current observations. | CDS account and API key are required; accept dataset terms. Dataset is CC-BY with attribution. | Hourly, global, 0.25° atmosphere grid, updated daily; historical series 1940 to present. Near-real-time latency is not suitable for an operational nowcast ingestion without delay accounting. |
| NOAA/NCEP GFS | Direct access is public GRIB2 through [NOMADS](https://www.nco.ncep.noaa.gov/pmb/products/gfs/nomads/) and the [GRIB filter](https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25_1hr.pl). This repository's adapter currently retrieves NOAA GFS fields **through Open-Meteo** (`https://api.open-meteo.com/v1/gfs`) plus model run metadata at `https://api.open-meteo.com/data/gfs_global/static/meta.json`; it is not a direct NOAA connection. The Open-Meteo adapter maps CAPE, CIN, humidity, precipitation, wind, init and valid times. | NOMADS public files need no credentials in the documented interface, but direct GRIB2 parsing is not implemented. Open-Meteo free API is eligible non-commercial use subject to daily limits and attribution. | NOAA GFS cycles are 00/06/12/18 UTC; Open-Meteo documents global GFS every six hours, 0.11° surface and 0.25° pressure-variable grids, hourly output (interpolated for some ranges). |
| Open-Meteo (current/hourly/historical) | Official JSON endpoints: `https://api.open-meteo.com/v1/forecast` for current/hourly; `https://api.open-meteo.com/v1/gfs` for selected GFS; `https://archive-api.open-meteo.com/v1/archive` for past weather; official docs at [Weather API](https://open-meteo.com/en/docs), [GFS API](https://open-meteo.com/en/docs/gfs-api), and [Historical API](https://open-meteo.com/en/docs/historical-weather-api). Current app adapter maps current + hourly forecast fields; archive retrieval is not yet implemented. | No key for eligible non-commercial use under documented free limits; attribution is required. Commercial use requires a commercial plan. Values are model products and not station observations. | India global-model forecast cadence is six hours; hourly time series. Historical ERA5/ERA5-Land available through archive API; coverage/resolution depends on the selected product. |
| NASA Earthdata GIBS | Public NASA [GIBS WMTS capabilities](https://gibs.earthdata.nasa.gov/wmts/epsg4326/best/getCapabilities.xml) and tiled imagery service can supply satellite basemap overlays; NASA [GIBS documentation](https://www.earthdata.nasa.gov/data/tools/gibs) lists imagery layers and WMTS/WMS. | Many browse layers are openly accessible; layer-by-layer metadata, attribution and usage restrictions still apply. This app has no tile client or imagery layer parser yet. | NRT availability and resolution vary by satellite layer; tiles are delivered at selectable map zooms and time values. |

Satellite/IMD portal notes above describe published catalog/access policy, not verification that a machine-readable API exists for every listed dataset. Provider access and legal terms should be rechecked before deployment.

## Remaining ingestion limitations (specialist feeds)

- Specialist calibrated Indian observation feeds still require authorization and a verified adapter. Public composite radar imagery, local model forecasts and NASA catalog events are independent of this registry.
- Generic JSON ingestion supports canonical endpoints; provider-specific adapters/mappings and actual source access still need to be supplied.
- Ingestion is at-least-once on a fixed interval and on API requests. Retry backoff, retention/archival, high-volume queueing, PostGIS geometry operations, and concurrent multi-worker scheduler coordination are not implemented.
- Research predictions and planning flags are not operationally validated; official emergency alerts and calibrated strike detections require authorized sources.
- The market page and weather pages display actual provider data when available, and label unavailable or cached data.
- Fusion aligns canonical point observations only. Radar mosaics, native satellite raster reprojection, optical flow and gap-filling are not implemented; missing values remain missing.
