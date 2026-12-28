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

## Free live radar research option (2026-12-28)

An opt-in IEM NEXRAD mosaic adapter is now implemented. It uses the public
[IEM NEXRAD composite documentation](https://mesonet.agron.iastate.edu/docs/nexrad_composites/)
and its current N0R PNG/georeferencing, not an unofficial Indian radar API.
No API key or radar subscription is required for this research feed. A
live fetch succeeded and returned a provider-generated timestamp
2026-12-28 09:49:05 UTC. The configured US region had no sampled strong echo
in that frame; **this is not evidence of clear skies**. The adapter verifies
frame age, palette layout, geographic transform and bounds, samples one
pixel every 0.04 degrees, and retains strong echoes or a single actual
sample when there are none. Palette zero is ambiguous/missing, not zero dBZ.
NOAA/IEM attribution is retained. The full mosaic incorporates observations
of different ages; its generation timestamp is not an individual scan time.

Enable **only for US research** in Render environment variables:
```
RADAR_PROVIDER=iem_nexrad_research
IEM_RADAR_BOUNDS=37.0,38.2,-86.0,-84.8
INGEST_RADAR_INTERVAL_SECONDS=300
```
Leave it disabled for Indian farm operations. The provider rejects Indian
coordinates and the Storm Tracking view identifies the coverage. Collect
successive frames with the service running; no track is fabricated if
the region lacks suitable echoes. Free Render services can sleep after
15 minutes of no inbound traffic and lose local history; do not use them as
a continuous warning service. There is no need to upgrade simply to run
the research demo. Review public service usage terms and rates before scale-up.

Historical replay (from backend/):
```sh
python -m app.services.radar_validation --count 8 --cache-dir /tmp/radar-archive
```
The tool downloads a bounded series of real historical frames, records
frame timestamps and hashes, and compares forecast centroid locations with
later radar clusters using a common nearest-initial-position match and a
stationary baseline. Unmatched forecasts are counted separately and missing
scores are null, not zero. Association is approximate and future radar
is a proxy reference, not independent ground truth. The selected archive
case is not a statistically representative dataset. See report JSON files in
`backend/app/model_artifacts/`. The first 10-frame region had no strong
echo samples; no motion score could be calculated.

## Access to Indian radar data

- [IMD Hyderabad radar images](https://mausam.imd.gov.in/hyderabad/radar/radarprd.html)
  can be inspected free in a browser; rendered screenshots are not canonical
  quantitative radar samples. Do not scrape or redistribute without authorization.
- [IMD Data Supply Portal](https://dsp.imdpune.gov.in/) is the official
  data request and cost-estimate route, including radar contacts.
  Ask for historical and near-real-time calibrated, georeferenced reflectivity
  frames in a machine-readable format, coverage/scan timing metadata,
  usage permissions and academic pricing. Ask for independent rain-gauge
  data and case labels as well. IMD may charge for derived radar products;
  student/institute concessions may be available (confirm current terms).
- NOAA/IEM US imagery is a useful research substitute, not Hyderabad
  coverage, and cannot establish scientific performance in India.

### Recorded historical check

An eight-frame event region (38.8–40.0°N, 88.4–87.2°W) was selected after
inspecting the first frame for strong echoes, May 16 2025 22:00–22:35 UTC.
The report `iem_radar_event.json` contains 8 × 961 real sampled positions
and provenance. The separate `iem_radar_quiet_region.json` contains 10 × 961
samples with no strong echoes. Event region results:

| Lead | Candidate tracks | Matched | Unmatched | Motion mean error (km) | Stationary mean error (km) |
|---|---:|---:|---:|---:|---:|
| 15 min | 36 | 17 | 19 | 19.307 | 12.711 |
| 30 min | 11 | 6 | 5 | 34.966 | 21.474 |

For this selected region and approximate matching, the motion baseline
performed worse than the stationary comparator. The mismatch rate is
substantial. No operational skill is demonstrated; improve association
and test against independent labelled tracks over many cases before using
motion projections for advisories. Data outside the cropped area are not
considered, so moving echoes may leave the evaluation region.
