# TerraWatch — AI-Powered Government Land Encroachment Detection and Monitoring Platform

TerraWatch is a full-stack geospatial monitoring platform engineered to help authorized officers track government land parcels, ingest historical and recent satellite imagery, run modular building-footprint detection, execute projected-CRS spatial intersection analysis, generate explainable risk scores, manage human-verified encroachment cases, and export PDF/CSV/GeoJSON reports.

> **Legal Disclaimer:** An AI detection or geographical polygon overlap reported by TerraWatch is solely an indicator of potential encroachment requiring human field verification and official ownership/permission checks. It must **never** be represented as legal proof of unauthorized occupation.

---

## 1. Key Features

- **Authentication & RBAC:** Argon2 password hashing, JWT access tokens, refresh token rotation with replay protection, logout revocation, password change, profile management, and role-based authorization (`ADMIN`, `LAND_OFFICER`, `VIEWER`).
- **Land Parcel Management:** Upload GeoJSON, KML, or Shapefile ZIP archives (with zip-slip path traversal protection), geometry validation, self-intersection auto-repair, CRS normalization, duplicate geometry hash detection, UTM projected-CRS area calculations, ownership records, search/filter, and audit history.
- **Interactive GIS Dashboard:** Built with React-Leaflet featuring OpenStreetMap street and configurable satellite basemaps, 7 toggleable layers (government land, public land, protected zones, existing/modified buildings, newly detected structures, potential encroachments, verified cases), risk intensity heatmap overlay, coordinate readout, district/parcel search, popups, legend, and fullscreen mode.
- **Satellite Imagery Management:** GeoTIFF, TIFF, PNG, and JPEG upload with Rasterio metadata extraction (and a TIFF GeoKey tag fallback for restricted Windows hosts). Non-georeferenced PNG/JPEG images are explicitly flagged as `preview-only` and blocked from geographical comparisons.
- **AI Building Detection Adapter:** Modular tiled-inference YOLO adapter with overlapping tile slicing and Non-Maximum Suppression (NMS). Standard COCO weights are intentionally **not** auto-downloaded; when `YOLO_MODEL_PATH` is empty, the platform runs in explicitly labeled **DEMO MODE**.
- **Temporal Change Detection:** Compares historical vs. recent building footprints (primary geometry method via IoU matching) plus OpenCV grayscale absolute-difference analysis as supporting evidence, flagging uncertainty for lighting/resolution mismatches.
- **Geospatial Encroachment Engine:** Shapely `STRtree` spatial index + automatic UTM zone selection for exact square-metre intersection areas, overlap percentages, containment classification (`FULLY_CONTAINED`, `PARTIAL_OVERLAP`, `PROXIMITY_ALERT`), configurable boundary tolerances, and restricted-zone overlap detection.
- **Explainable Risk Scoring (0–100):** Weighted, reproducible scoring across 5 configurable factors: spatial overlap (35%), detection confidence (20%), temporal change evidence (20%), land restriction classification (15%), and boundary/data quality (10%), with provisional flagging when inputs are incomplete.
- **Case Management & Verification:** Auto-generated cases linked to parcels and buildings, mini-map evidence view, officer assignment, status workflow (`NEW`, `UNDER_REVIEW`, `VERIFICATION_REQUIRED`, `VERIFIED`, `DISMISSED`, `RESOLVED`), mandatory reason enforcement for dismissal/resolution, evidence file upload/download, and immutable verification history.
- **Analytics & Reports:** Real database-backed Recharts dashboards (KPIs, risk distribution, monthly trends, district & parcel breakdowns, building detection trends) and PDF (ReportLab with branding & disclaimer), CSV, and GeoJSON report exports.
- **Notifications, Audit Logs & Settings:** In-app notification bell with unread badges, optional SMTP alerts, searchable audit trail, and configurable risk weights & spatial tolerance settings.

---

## 2. Technology Stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, React Router, React-Leaflet, Leaflet, Recharts, Axios, Lucide React, React Hook Form, Zod, Vitest |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, GeoPandas, Shapely, PyProj, Rasterio (with Pillow TIFF GeoKey fallback), OpenCV, NumPy, Pandas, Scikit-learn, ReportLab |
| **Database** | PostgreSQL + PostGIS (Docker / production, Alembic migration with GiST spatial indexes) + SQLite local fallback for machines without PostgreSQL |
| **AI / ML** | PyTorch + Ultralytics YOLO adapter (`YOLO_MODEL_PATH`), tiled inference + overlap NMS |
| **Security** | Argon2 (`argon2-cffi`), JWT + Refresh Token Rotation, RBAC, zip-slip protection, rate limiting, CORS |
| **Deployment** | Docker, Docker Compose, Nginx reverse proxy, Pytest, Swagger/OpenAPI |

---

## 3. Project Structure

```text
TerraWatch/
├── backend/
│   ├── alembic/                  # Database migrations (PostGIS + GiST indexes on PostgreSQL)
│   ├── app/
│   │   ├── ai/                   # BuildingDetectorAdapter (tiled YOLO + NMS + DEMO mode)
│   │   ├── api/routes/           # auth, parcels, imagery, detection, change_detection, encroachment, analytics, reports, admin
│   │   ├── core/                 # config, Argon2/JWT security, rate limiter, exception handlers
│   │   ├── database/             # SQLAlchemy engine, Base, session
│   │   ├── detection/            # encroachment_engine.py, change_engine.py
│   │   ├── geospatial/           # geometry.py (UTM projection), parsers.py, imagery.py
│   │   ├── middleware/           # Request logging & security headers
│   │   ├── models/               # 19 normalized SQLAlchemy entities
│   │   ├── reports/              # PDF (ReportLab), CSV, GeoJSON generators
│   │   ├── risk/                 # Explainable 0–100 risk scorer
│   │   ├── schemas/              # Pydantic v2 validation schemas
│   │   ├── services/             # analysis, audit, notifications, background jobs
│   │   └── main.py               # FastAPI entrypoint
│   ├── tests/                    # Pytest unit & integration suite
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/           # Shared UI badges, banners, states
│   │   ├── contexts/             # AuthContext
│   │   ├── layouts/              # MainLayout (sidebar, notification bell, DEMO badge)
│   │   ├── pages/                # 14 complete routed pages
│   │   ├── services/             # Axios API client with refresh-token interceptor
│   │   ├── test/                 # Vitest + React Testing Library tests
│   │   ├── types/                # TypeScript domain interfaces
│   │   └── utils/                # Formatters & badge helpers
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── datasets/
│   ├── sample_parcels/           # Generated fictional GeoJSON parcels
│   ├── sample_buildings/         # Generated fictional GeoJSON building footprints
│   └── sample_satellite/         # Synthetic EPSG:4326 GeoTIFFs (Jan 2025 vs Dec 2026)
├── ml/
│   ├── models/README.md          # Trained building-footprint checkpoint setup guide
│   └── inference/predict.py      # Standalone CLI inference helper
├── scripts/
│   ├── generate_demo_data.py     # Real spatial intersection demo seeder
│   └── initialize_database.py    # Schema + optional demo seed runner
├── docs/
│   ├── architecture.md
│   ├── api_documentation.md
│   └── dataset_documentation.md
├── docker-compose.yml
├── .env.example
└── BUILD_PROGRESS.md
```

---

## 4. Quick Start

### Option A — Docker Compose (Recommended for PostgreSQL + PostGIS)

```bash
cp .env.example .env
# Edit .env and set strong random JWT_SECRET_KEY / JWT_REFRESH_SECRET_KEY values
docker compose up --build
```

Then seed the fictional DEMO dataset (in a second terminal):

```bash
docker compose exec backend python /app/scripts/generate_demo_data.py
```

- **Frontend:** http://localhost:5173
- **Backend API:** http://localhost:8000/api
- **Swagger / OpenAPI Docs:** http://localhost:8000/docs

### Option B — Local Development (without Docker/PostgreSQL)

```bash
# 1. Install backend packages
pip install -r backend/requirements.txt

# 2. Initialize local SQLite database + run real spatial demo intersections
python scripts/initialize_database.py

# 3. Start FastAPI backend
cd backend
uvicorn app.main:app --reload --port 8000

# 4. In another terminal, install and start React frontend
cd frontend
npm install
npm run dev
```

---

## 5. Fictional Demo Login Credentials

> All demo accounts and spatial records are **explicitly fictional** sample data for demonstration only.

| Role | Email | Password | Permissions |
| --- | --- | --- | --- |
| **ADMIN** | `admin@terrawatch.demo` | `Admin@12345` | Full access (users, settings, parcels, analysis, audit logs, reports) |
| **LAND_OFFICER** | `officer@terrawatch.demo` | `Officer@12345` | Upload parcels/imagery, run analysis, verify cases, export reports |
| **VIEWER** | `viewer@terrawatch.demo` | `Viewer@12345` | Read-only access to parcels, GIS map, cases, analytics, reports |

---

## 6. Running Tests

### Backend (Pytest)
```bash
python -m pytest backend/tests/test_terrawatch.py -v
```

### Frontend (Vitest & TypeScript Check)
```bash
cd frontend
npx tsc --noEmit
npm run test
npm run build
```

---

## 7. AI Model Weights & External Datasets

TerraWatch does **not** fabricate AI detections or download standard COCO YOLO weights (which perform poorly on overhead satellite rooftops).

To enable live YOLO building-footprint inference:
1. Train or obtain a satellite building-footprint detection checkpoint (`.pt`) using datasets such as **SpaceNet**, **Inria Aerial Image Labeling**, **WHU Building Dataset**, or **Microsoft/Google Open Buildings**.
2. Place the `.pt` checkpoint in `ml/models/`.
3. Set `YOLO_MODEL_PATH=/app/ml/models/your_building_detector.pt` in `.env` and restart the backend.
4. See [ml/models/README.md](ml/models/README.md) and [docs/dataset_documentation.md](docs/dataset_documentation.md) for licensing and training details.

---

## 8. Known Limitations

- Local Windows environments with **Smart App Control / Application Control** may block unsigned native binary wheels (`rasterio._warp` and `rollup.win32-x64-msvc.node`). The backend includes a standards-compliant Pillow TIFF GeoKey fallback for GeoTIFF metadata extraction on restricted Windows hosts, while Docker (`linux/amd64`) runs the full native GDAL/Rasterio + PostGIS + Vite toolchain without restriction.
- Real satellite imagery (Sentinel-2, Planet, Maxar) and building-footprint model weights are external resources and must be provisioned separately with appropriate licenses.
