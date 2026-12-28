# Research rainfall forecasting and reflectivity echo tracking

Both features are available in the React navigation (AI Nowcasting and Storm Tracking) and in the FastAPI OpenAPI docs. Neither is an operational warning system.

## Rainfall model

The bundled JSON artifact was fitted from 26,304 hourly precipitation values retrieved from the [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api), ERA5 reanalysis, requested 17.4° N, 78.5° E; returned grid 17.5° N, 78.5° E. Training uses 2023–2024 only, and chronological held-out evaluation uses 2025. There are 17,518 training and 8,758 test examples; examples straddling the target split are excluded. Metrics are for reanalysis, **not independent rain-gauge observations**. The artifact contains the source query, hourly payload hash, feature scales, coefficients and metrics. No raw proprietary data or credentials are bundled.

Direct ridge regression predicts each of the next three hourly precipitation totals from the prior 24 hourly totals (last value, rolling means of 3, 6, 24 hours) and time-of-day cyclic features. Predictions are clipped at zero. The evaluation also compares persistence and training-mean climatology.

| Horizon | Ridge MAE | Persistence MAE | Ridge RMSE | Persistence RMSE |
|---|---:|---:|---:|---:|
| 1h | 0.095083 | 0.087303 | 0.363420 | 0.382519 |
| 2h | 0.130944 | 0.122813 | 0.453551 | 0.499321 |
| 3h | 0.150219 | 0.143891 | 0.496445 | 0.566266 |

Units: mm per hour. Ridge lowers RMSE but persistence lowers MAE at all horizons. The model is not established as better overall. Wet-hour critical success index (threshold 0.1 mm) and climatology metrics are in the artifact and API.

Reproduce from the backend directory:
```sh
python -m app.services.rainfall_model
```
Optional `--input-json path.json` for the same provider payload; `--output`, `--latitude`, `--longitude`, `--start`, `--end`, `--split` are supported for retraining. Archive revisions may change the hash and results. Inference is limited to within 25 km of the artifact's grid and queries recent Open-Meteo forecast-model estimates at the grid, not actual farm observations. Missing, malformed or stale input fails closed. The current artifact has not been calibrated on that different real-time input product; it provides no probability, uncertainty interval or warning. Open-Meteo public endpoint terms and quota apply; review before commercial operation.

- GET /api/v1/rainfall/model — methodology, provenance and metrics.
- GET /api/v1/rainfall/nowcast?latitude=17.5&longitude=78.5 — research forecast and persistence comparator.

## Radar tracker

Consumes stored canonical georeferenced reflectivity samples from the existing ingestion service. Configure an authorized `RADAR_API_URL` or `RADAR_API_URLS` (and `RADAR_API_KEY` if required) in Render. A radar feed must provide time-aligned UTC frame timestamps, WGS84 coordinates, source, product, station_id (where available), reflectivity_dbz and units.reflectivity_dbz = dBZ. Each frame should include valid below-threshold data too, so a clear frame terminates an old track. Configure `INGEST_INTERVAL_SECONDS` to suit the actual provider cadence and quota, e.g. 300 seconds if supported. Raw radar images, polar volume decoding and public/IMD feed provisioning are not implemented.

For each radar stream the tracker clusters points ≥40 dBZ connected within 5 km, deduplicates coincident points, computes a spherical centroid, then links nearest clusters across adjacent frames with a maximum 100 km/h speed and 30-minute gap. Tracks require ≥2 frames, latest ≤20 minutes old. Returns peak reflectivity, point count, timestamped history, speed and bearing, with 15/30-minute constant-motion extrapolation for moving echoes. No warning is inferred. Limits: simple association may mislink splitting/merging echoes and partial frames; 5,000 stored samples may truncate a frame. The API flags that cap. A lack of tracks is not evidence of clear skies.

- GET /api/v1/storm-tracks — latest research tracks (or explicit unavailable).

## Render and validation

The root Dockerfile already packages backend app files and React build, including the artifact. No new Python dependencies or model downloads on startup. Existing Render service must deploy the new Git commit; data provider egress and quotas must be available. Tests use clearly identified radar fixtures for algorithm correctness; these do not validate real radar tracking. Required before real farmer decisions: authorized radar feed with sufficient history, independently measured rain gauge and radar verification, regional cross-validation, calibration against real-time inputs, false alarm and missed-event studies, safe operational thresholds, and expert review. Official warnings remain separate.
