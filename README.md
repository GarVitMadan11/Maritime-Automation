# pyTan Maritime — Demurrage & Detention Operations Bridge

Production full-stack maritime logistics automation platform for mid-market **NVOCCs, Ocean Freight Forwarders, Customs Brokers / CHAs, and Port Drayage Operators**.

## Core Capabilities

- **Multi-Container PDF & Email Attachment Intelligence (`backend/extractor.py`):** Table-aware parsing of real carrier Arrival Notices & Ocean Bills of Lading (extracts 1-to-N containers, equipment types `20DC`/`40HC`/`40RF`, vessel/voyage, MBL/HBL, POL/POD, explicit or ETA-derived Last Free Day, strict ISO 6346 check-digit verification, and automatic watermark-noise repair).
- **Dual-Clock Demurrage & Detention Engine:** Tracks both **Port Demurrage** (Discharge → Full Gate-Out) and **Empty Return Detention** (Gate-Out → Depot Return) with equipment- and port-calibrated daily tariff exposure.
- **Interactive WebGL Dark Nautical Map (`MapLibre GL` + `OpenSeaMap` + `searoute`):** Renders genuine water-only shipping corridors (`POL -> POD`) with nautical-mile distances and estimated transit days.
- **1-Click FMC OSRA 2022 / Carrier Dispute Dossier PDF (`ReportLab`):** Generates a print-ready formal dispute & waiver dossier PDF ready to attach to carrier billing portals.
- **7-Day Historical Leakage Audit Generator (Batch `.zip` → Executive PDF):** Drop a prospect's `.zip` of historical carrier notices to generate a branded audit report PDF showing leaked dollars, disputable invoices, and 12-month savings.
- **1-Click Excel (`.xlsx`) & CSV Ledger Export + Multi-Tenant Workspaces:** Isolated client workspaces via `X-Workspace-Id` and formatted multi-sheet Excel exports ready for CargoWise, Magaya, and Google Sheets.
- **Live Shared-Inbox PDF-Attachment Auto-Ingestion (`backend/inbox_worker.py`):** Supports both IMAP/SSL and Microsoft 365 Graph API, extracting PDF attachments automatically.
- **Cookie-Free Daily 15-Prospect Maritime Lead Engine (`backend/lead_engine.py`):** Discovers mid-market maritime operators (15–150 employees, excluding Tier-1 giants) across **US, UK, Europe, Australia, Gulf, South America, and India** with **zero LinkedIn session cookies**.

---

## Quick Start (Local)

```powershell
# 1. Create virtual environment & install Python dependencies
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt

# 2. Build the React/Vite frontend
npm install
npm run build

# 3. Start the unified FastAPI + SPA production server
.\.venv\Scripts\uvicorn.exe backend.main:app --host 0.0.0.0 --port 8000 --reload
```

Open **http://localhost:8000** in your browser.

### Run Verification Suite (Real Carrier PDFs + APIs)
```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/test_real_pdf_extraction.py
```

---

## Production Deployment

### Docker Compose (VPS / Cloud)
```bash
cp .env.example .env
docker compose up --build -d
```

### 1-Click Render Deploy
Push this repository to GitHub and connect it to **Render Blueprint** — [render.yaml](render.yaml) automatically builds the multi-stage [Dockerfile](Dockerfile) and configures `/api/health`.
