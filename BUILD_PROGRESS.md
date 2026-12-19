# TerraWatch Build Progress

**Project:** TerraWatch – AI-Powered Government Land Encroachment Detection and Monitoring Platform
**Status:** Core Application Implemented & Backend Verified (See Verification Notes Below)

## Environment Notes
- Local host: Windows, Python 3.14.2, Node v24.15.0, npm 11.12.1.
- `docker` and `psql` are **not installed** locally; Docker Compose (`postgis/postgis:16-3.4`), backend/frontend Dockerfiles, Nginx config, and PostGIS Alembic migration (`0001_initial_schema.py`) are authored and ready for Docker hosts.
- Windows Application Control policy on this host blocks two unsigned native binaries:
  1. `rasterio._warp` — handled gracefully with a standards-compliant Pillow TIFF GeoKey fallback (`33550`, `33922`, `34735`) so GeoTIFF metadata/bounds/resolution still work locally.
  2. `@rollup/rollup-win32-x64-msvc` — blocks local `vite build` and `vitest run` on this specific Windows host. Frontend TypeScript compilation (`npx tsc --noEmit`) passes with **0 errors**, and Docker (`linux/amd64`) runs the full Vite/Rollup build without restriction.

---

## Completed Checklist

### Phase 1 — Foundation
- [x] Inspect workspace and tools
- [x] Create `BUILD_PROGRESS.md`, `.gitignore`, `.env.example`
- [x] Author `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`
- [x] Configure database layer (PostgreSQL/PostGIS primary + SQLite local fallback)
- [x] Health endpoints (`/api/health`, `/api/health/db`)

### Phase 2 — Auth, Users & Land Parcels
- [x] 19 normalized SQLAlchemy models in `backend/app/models/entities.py`
- [x] Alembic config & `0001_initial_schema.py` migration with PostGIS geometry columns & GiST indexes
- [x] Argon2 password hashing, JWT access tokens, refresh token rotation with replay detection, logout, password change, RBAC (`ADMIN`, `LAND_OFFICER`, `VIEWER`)
- [x] GeoJSON / KML / Shapefile ZIP upload with zip-slip protection, self-intersection auto-repair, CRS validation, duplicate geometry hashing, and UTM projected-CRS area math
- [x] Full Parcel CRUD, search, filtering, history, and GeoJSON endpoints

### Phase 3 — Core Geospatial, AI Detection, Temporal Change & Risk Scoring
- [x] Automatic UTM zone selection (`choose_utm_crs`) for exact square-metre calculations
- [x] Spatial intersection engine (`STRtree` index, contained/partial/proximity, configurable tolerance, restricted-zone check)
- [x] Explainable 0–100 risk scorer (35/20/20/15/10 configurable weights, factor breakdown, data quality, provisional flag)
- [x] Satellite imagery pipeline (GeoTIFF/TIFF/PNG/JPEG, previews, metadata extraction, preview-only gating)
- [x] Modular YOLO building-footprint adapter (`BuildingDetectorAdapter`, tiled inference + overlap NMS + explicit DEMO MODE fallback)
- [x] Temporal change detection (footprint IoU geometry comparison + OpenCV grayscale diff + uncertainty flags)

### Phase 4 — Case Management, Analytics, Reports, Notifications & Audit
- [x] Auto-created cases from real spatial intersection calculations
- [x] Case lifecycle (`NEW`, `UNDER_REVIEW`, `VERIFICATION_REQUIRED`, `VERIFIED`, `DISMISSED`, `RESOLVED`), mandatory reason for dismissal/resolution, assignment, evidence uploads, history
- [x] Real DB-backed analytics endpoints (`overview`, `risk-distribution`, `trends`, `geographical`)
- [x] Report generator (branded PDF via ReportLab with legal disclaimer, CSV, GeoJSON)
- [x] In-app notifications, optional SMTP alert sender, searchable audit logs, system settings, background job tracking
- [x] `scripts/generate_demo_data.py` & `scripts/initialize_database.py` (executed and verified)

### Phase 5 — Interactive React GIS Frontend
- [x] Dark navy enterprise GIS design system (Tailwind CSS)
- [x] AuthContext + Axios client with JWT & automatic refresh token rotation
- [x] Responsive `MainLayout` with 12-item sidebar, notification center, DEMO badge, legal indicator
- [x] All 14 routed pages implemented: Login, Overview, GIS Monitoring (React-Leaflet + 7 layers + heatmap + fullscreen + popups + legend + coords), Land Parcels, Satellite Imagery, AI Detection, Change Analysis, Encroachment Cases, Case Detail (mini-map + risk bar chart + workflow + evidence + audit), Risk Analytics, Reports, User Management, Audit Logs, Settings

### Phase 6 — Testing, Verification & Documentation
- [x] Backend Pytest suite executed: **9 passed in 1.42s**
- [x] Frontend TypeScript type check (`npx tsc --noEmit`): **0 errors**
- [x] Demo dataset seeded with real Shapely intersections: **6 parcels, 3 zones, 24 buildings, 17 computed cases, 2 synthetic EPSG:4326 GeoTIFFs, 3 sample reports**
- [x] Live FastAPI server smoke verification passed (health, login, analytics, parcels/buildings GeoJSON, cases, model status, OpenAPI, reports, audit logs)
- [x] Documentation completed (`README.md`, `docs/architecture.md`, `docs/api_documentation.md`, `docs/dataset_documentation.md`, `ml/models/README.md`)
- [ ] Local `vite build` / `vitest run` & Docker Compose live startup (blocked locally by missing Docker CLI and Windows Application Control blocking Rollup native `.node` DLL; ready to run on Linux/Docker)
