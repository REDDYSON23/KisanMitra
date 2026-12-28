# KisanMitra development and release checklist

The React/Vite dashboard and FastAPI observation pipeline are working foundations, **not** a validated severe-weather warning system.

## Delivered in this change
- Safeguards around custom HTTP provider URLs: HTTPS-only by default; block credentials, fragments, private/IP-metadata endpoints, and redirects.
- 10 MB response cap, explicit local-development-only URL override.
- Frontend API timeout, structured error messages, allowed observation source checks, and safer request serialization.
- GitHub Actions checks for frontend tests/build and backend pytest on Python 3.12.
- Regression tests for URL validation.

## Still required before a public operational launch
- Obtain and authorize reliable local radar, lightning, satellite, and weather feeds; verify update timeliness and spatial coverage.
- Obtain historical *labeled* storm cases and conduct independent model/forecast calibration and verification.
- Implement and validate storm-cell tracking and nowcasting against real sequences, not demo imagery.
- Review agronomic recommendations with regional crop specialists and provide confidence/source timestamps.
- Add authentication, abuse protection, privacy/consent, observability, deployment secrets, backups and disaster recovery.
- Build an Android/iOS client only after the API contract and alerts have reliable operational tests.

## Verification
Run `npm ci && node --test src/*.test.js src/services/*.test.js && npm run build`.
Run `python -m pip install -r backend/requirements.txt && python -m pytest backend/tests -q`.
CI automatically runs these on PRs. For local HTTP mock feeds, set
`KISANMITRA_ALLOW_PRIVATE_PROVIDER_URLS=true` **only** in an isolated trusted development environment.
Do not use this override on a publicly reachable deployment.
