"""
pyTan Maritime Operations & Lead Intelligence — FastAPI Production Server
Serves both REST APIs (/api/*) and the compiled Vite frontend (dist/) for single-container deployment.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.database import (
    DB_PATH,
    get_conn,
    init_db,
    log_event,
    row_to_event,
    row_to_lead,
    row_to_shipment,
    utc_now,
)
from backend.extractor import (
    build_dispute_packet,
    build_whatsapp_chase_payload,
    extract_maritime_document,
)
from backend.lead_engine import generate_daily_maritime_leads

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
REAL_PDF_DIR = ROOT_DIR / "tests" / "real_pdfs"
DIST_DIR = ROOT_DIR / "dist"

app = FastAPI(
    title="pyTan Maritime Demurrage Shield & Lead Engine",
    version="2.0.0",
    description="Production maritime document extraction, dual-clock demurrage/detention intelligence, and cookie-free daily lead generation.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LeadGenerateRequest(BaseModel):
    regions: list[str] = ["All"]
    count: int = 15


class LeadStatusUpdate(BaseModel):
    status: str


def _seed_initial_shipments_if_empty() -> None:
    with get_conn() as conn:
        existing = conn.execute("SELECT COUNT(*) FROM shipments").fetchone()[0]
        if existing > 0:
            return

        today = date.today()
        seed_rows = [
            {
                "id": "MDP-2601-01",
                "vessel": "MSC MAYA",
                "voyage": "418W",
                "container": "MSCU1234566",
                "equipment_type": "40HC",
                "seal_no": "FX902184",
                "carrier": "MSC",
                "mbl": "MEDUNY884120",
                "hbl": "PYT-NYC-8812",
                "pol": "Rotterdam (NLRTM)",
                "pod": "New York / NJ (USNYC)",
                "terminal": "APM Terminal Elizabeth",
                "eta": (today - timedelta(days=2)).isoformat(),
                "deadline": (today + timedelta(days=2)).isoformat(),
                "deadline_source": "explicit",
                "free_days": 4,
                "days_left": 2,
                "detention_days_left": 6,
                "daily_tariff_usd": 280,
                "accrued_exposure_usd": 0,
                "customs_status": "cleared",
                "freight_hold": "released",
                "status": "critical",
                "accuracy": 100,
                "failures": [],
                "source_file": "MSC_ArrivalNotice_USNYC.pdf",
            },
            {
                "id": "MDP-2601-02",
                "vessel": "MAERSK ELBA",
                "voyage": "516N",
                "container": "MRSU0238850",
                "equipment_type": "40RF",
                "seal_no": "ML-BR0648243",
                "carrier": "MAERSK",
                "mbl": "250600904",
                "hbl": "PYT-SAV-4410",
                "pol": "Santos (BRSSZ)",
                "pod": "Savannah (USSAV)",
                "terminal": "Garden City Terminal",
                "eta": (today - timedelta(days=1)).isoformat(),
                "deadline": (today + timedelta(days=3)).isoformat(),
                "deadline_source": "explicit",
                "free_days": 4,
                "days_left": 3,
                "detention_days_left": 7,
                "daily_tariff_usd": 480,
                "accrued_exposure_usd": 0,
                "customs_status": "cleared",
                "freight_hold": "released",
                "status": "urgent",
                "accuracy": 100,
                "failures": [],
                "source_file": "maersk_bol.pdf",
            },
            {
                "id": "MDP-2601-03",
                "vessel": "CMA CGM MARCO POLO",
                "voyage": "9887",
                "container": "CMAU4821902",
                "equipment_type": "40HC",
                "seal_no": "SL345566",
                "carrier": "CMA CGM",
                "mbl": "MBLCOPY87667888",
                "hbl": "PLMAAJEA00081",
                "pol": "Chennai (INMAA)",
                "pod": "Jebel Ali (AEJEA)",
                "terminal": "DP World Terminal 2",
                "eta": (today + timedelta(days=1)).isoformat(),
                "deadline": (today + timedelta(days=6)).isoformat(),
                "deadline_source": "derived_eta_plus_5d",
                "free_days": 5,
                "days_left": 6,
                "detention_days_left": 10,
                "daily_tariff_usd": 245,
                "accrued_exposure_usd": 0,
                "customs_status": "cleared",
                "freight_hold": "released",
                "status": "clean",
                "accuracy": 100,
                "failures": [],
                "source_file": "fresa_arrival_notice.pdf",
            },
            {
                "id": "MDP-2601-04",
                "vessel": "EVER EXCEL",
                "voyage": "0987W",
                "container": "TRHU3999270",
                "equipment_type": "20DC",
                "seal_no": "042165",
                "carrier": "EVERGREEN",
                "mbl": "EGLV14900821",
                "hbl": "PYT-FXT-2201",
                "pol": "Ningbo (CNNGB)",
                "pod": "Felixstowe (GBFXT)",
                "terminal": "Trinity Terminal",
                "eta": (today - timedelta(days=4)).isoformat(),
                "deadline": None,
                "deadline_source": "missing",
                "free_days": 5,
                "days_left": None,
                "detention_days_left": 4,
                "daily_tariff_usd": 215,
                "accrued_exposure_usd": 430,
                "customs_status": "cbp_hold",
                "freight_hold": "review_required",
                "status": "exception",
                "accuracy": 50,
                "failures": [
                    "Watermark-noise repaired from 'TRHU399927T0' → 'TRHU3999270' (verify against physical B/L)",
                    "free_time_deadline: missing — CRITICAL: demurrage exposure cannot be calculated",
                ],
                "source_file": "Evergreen_Notice_GBFXT.pdf",
            },
            {
                "id": "MDP-2601-05",
                "vessel": "ONE COMMITMENT",
                "voyage": "064E",
                "container": "ONEU9042117",
                "equipment_type": "40HC",
                "seal_no": "ON774120",
                "carrier": "ONE",
                "mbl": "ONEYINNSA4901",
                "hbl": "PYT-NSA-9021",
                "pol": "Singapore (SGSIN)",
                "pod": "Nhava Sheva / JNPT (INNSA)",
                "terminal": "BMCT Terminal",
                "eta": today.isoformat(),
                "deadline": (today + timedelta(days=5)).isoformat(),
                "deadline_source": "explicit",
                "free_days": 5,
                "days_left": 5,
                "detention_days_left": 9,
                "daily_tariff_usd": 135,
                "accrued_exposure_usd": 0,
                "customs_status": "cleared",
                "freight_hold": "released",
                "status": "clean",
                "accuracy": 100,
                "failures": [],
                "source_file": "ONE_ArrivalNotice_INNSA.pdf",
            },
        ]

        now = utc_now()
        for r in seed_rows:
            conn.execute(
                """
                INSERT INTO shipments (
                    id, created_at, vessel, voyage, container, equipment_type, seal_no,
                    carrier, mbl, hbl, pol, pod, terminal, eta, deadline, deadline_source,
                    free_days, days_left, detention_days_left, daily_tariff_usd, accrued_exposure_usd,
                    customs_status, freight_hold, status, accuracy, failures_json, source_file, raw_excerpt
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["id"], now, r["vessel"], r["voyage"], r["container"], r["equipment_type"], r["seal_no"],
                    r["carrier"], r["mbl"], r["hbl"], r["pol"], r["pod"], r["terminal"], r["eta"],
                    r["deadline"], r["deadline_source"], r["free_days"], r["days_left"], r["detention_days_left"],
                    r["daily_tariff_usd"], r["accrued_exposure_usd"], r["customs_status"], r["freight_hold"],
                    r["status"], r["accuracy"], json.dumps(r["failures"]), r["source_file"], "",
                ),
            )
    log_event("SYSTEM_INIT", "Seeded baseline multi-port container ledger", metadata={"count": len(seed_rows)})


def _insert_shipment_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    now = utc_now()
    saved: list[dict[str, Any]] = []
    with get_conn() as conn:
        for r in records:
            conn.execute(
                """
                INSERT OR REPLACE INTO shipments (
                    id, created_at, vessel, voyage, container, equipment_type, seal_no,
                    carrier, mbl, hbl, pol, pod, terminal, eta, deadline, deadline_source,
                    free_days, days_left, detention_days_left, daily_tariff_usd, accrued_exposure_usd,
                    customs_status, freight_hold, status, accuracy, failures_json, source_file, raw_excerpt
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["id"], now, r["vessel"], r.get("voyage"), r["container"], r.get("equipment_type", "40HC"),
                    r.get("seal_no"), r["carrier"], r.get("mbl"), r.get("hbl"), r.get("pol"), r["pod"],
                    r.get("terminal"), r.get("eta"), r.get("deadline"), r.get("deadline_source", "explicit"),
                    r.get("free_days", 5), r.get("days_left"), r.get("detention_days_left", 7),
                    r.get("daily_tariff_usd", 245), r.get("accrued_exposure_usd", 0),
                    r.get("customs_status", "cleared"), r.get("freight_hold", "released"),
                    r["status"], r.get("accuracy", 100), json.dumps(r.get("failures", [])),
                    r.get("source_file"), r.get("raw_excerpt", ""),
                ),
            )
            r_copy = dict(r)
            r_copy["created_at"] = now
            saved.append(r_copy)
    return saved


@app.on_event("startup")
def startup() -> None:
    init_db()
    _seed_initial_shipments_if_empty()


@app.get("/api/health")
def health() -> dict[str, Any]:
    real_pdfs = sorted([p.name for p in REAL_PDF_DIR.glob("*.pdf")]) if REAL_PDF_DIR.exists() else []
    with get_conn() as conn:
        s_count = conn.execute("SELECT COUNT(*) FROM shipments").fetchone()[0]
        l_count = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        e_count = conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
    return {
        "status": "operational",
        "version": "2.0.0",
        "database": str(DB_PATH.name),
        "shipments_count": s_count,
        "leads_count": l_count,
        "audit_events_count": e_count,
        "serper_live_enabled": bool(os.environ.get("SERPER_API_KEY")),
        "linkedin_cookies_used": False,
        "real_test_pdfs": real_pdfs,
    }


@app.get("/api/shipments")
def list_shipments() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM shipments ORDER BY created_at DESC").fetchall()
    shipments = [row_to_shipment(r) for r in rows]
    return {"shipments": shipments, "analytics": _compute_analytics(shipments)}


def _compute_analytics(shipments: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(shipments)
    clean = sum(1 for s in shipments if s["status"] == "clean")
    urgent = sum(1 for s in shipments if s["status"] in {"urgent", "critical"})
    exceptions = sum(1 for s in shipments if s["status"] == "exception")
    at_risk_usd = sum(
        (s["daily_tariff_usd"] * 4) + s["accrued_exposure_usd"]
        for s in shipments
        if s["status"] in {"exception", "critical", "urgent"}
    )
    protected_usd = clean * 1450

    by_carrier: dict[str, int] = {}
    by_pod: dict[str, int] = {}
    for s in shipments:
        by_carrier[s["carrier"]] = by_carrier.get(s["carrier"], 0) + 1
        pod_short = (s["pod"] or "Unknown").split(",")[0].strip()
        by_pod[pod_short] = by_pod.get(pod_short, 0) + 1

    return {
        "total_tracked": total,
        "clean_count": clean,
        "urgent_count": urgent,
        "exception_count": exceptions,
        "at_risk_usd": at_risk_usd,
        "protected_usd": protected_usd,
        "compliance_score": round(((total - exceptions) / total) * 100, 1) if total else 100.0,
        "by_carrier": [{"label": k, "count": v} for k, v in sorted(by_carrier.items(), key=lambda x: -x[1])[:6]],
        "by_pod": [{"label": k, "count": v} for k, v in sorted(by_pod.items(), key=lambda x: -x[1])[:6]],
    }


@app.post("/api/shipments/upload")
async def upload_document(file: UploadFile = File(...)) -> dict[str, Any]:
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty file uploaded")
    extracted = extract_maritime_document(file.filename or "document.pdf", raw_bytes)
    saved = _insert_shipment_records(extracted["records"])
    log_event(
        "DOCUMENT_INGESTED",
        f"Parsed {extracted['filename']} ({extracted['page_count']}p) → {len(saved)} container(s)",
        entity_id=saved[0]["id"] if saved else None,
        metadata={"vessel": extracted["vessel"], "pod": extracted["pod"], "mbl": extracted["mbl"]},
    )
    return {"extraction": extracted, "saved_records": saved}


@app.post("/api/shipments/test-real-pdf/{filename}")
def test_real_pdf(filename: str) -> dict[str, Any]:
    safe_name = Path(filename).name
    target = REAL_PDF_DIR / safe_name
    if not target.exists() or target.suffix.lower() != ".pdf":
        raise HTTPException(status_code=404, detail=f"Real PDF '{safe_name}' not found")
    extracted = extract_maritime_document(safe_name, target.read_bytes())
    saved = _insert_shipment_records(extracted["records"])
    log_event(
        "REAL_PDF_VERIFIED",
        f"Audited real carrier PDF '{safe_name}' → {len(saved)} container record(s)",
        entity_id=saved[0]["id"] if saved else None,
        metadata={"vessel": extracted["vessel"], "pod": extracted["pod"], "deadline_source": extracted["deadline_source"]},
    )
    return {"extraction": extracted, "saved_records": saved}


@app.patch("/api/shipments/{shipment_id}/resolve")
def resolve_shipment(shipment_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM shipments WHERE id = ?", (shipment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        conn.execute(
            """
            UPDATE shipments
            SET status = 'clean', accuracy = 100, failures_json = '[]',
                customs_status = 'cleared', freight_hold = 'released'
            WHERE id = ?
            """,
            (shipment_id,),
        )
        updated = row_to_shipment(conn.execute("SELECT * FROM shipments WHERE id = ?", (shipment_id,)).fetchone())
    log_event("EXCEPTION_RESOLVED", f"Compliance officer cleared {updated['container']}", entity_id=shipment_id)
    return {"shipment": updated}


@app.delete("/api/shipments/{shipment_id}")
def delete_shipment(shipment_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM shipments WHERE id = ?", (shipment_id,))
    log_event("RECORD_REMOVED", f"Archived shipment {shipment_id}", entity_id=shipment_id)
    return {"deleted": shipment_id}


@app.post("/api/shipments/{shipment_id}/dispute-packet")
def generate_dispute(shipment_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM shipments WHERE id = ?", (shipment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        shipment = row_to_shipment(row)
        conn.execute("UPDATE shipments SET dispute_generated_at = ? WHERE id = ?", (utc_now(), shipment_id))
    packet = build_dispute_packet(shipment)
    log_event("DISPUTE_GENERATED", f"Generated carrier dispute dossier for {shipment['container']}", entity_id=shipment_id)
    return packet


@app.post("/api/shipments/{shipment_id}/whatsapp-chase")
def whatsapp_chase(shipment_id: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM shipments WHERE id = ?", (shipment_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        shipment = row_to_shipment(row)
        conn.execute("UPDATE shipments SET whatsapp_chased_at = ? WHERE id = ?", (utc_now(), shipment_id))
    payload = build_whatsapp_chase_payload(shipment)
    log_event("WHATSAPP_CHASE", f"Prepared WhatsApp drayage dispatch alert for {shipment['container']}", entity_id=shipment_id)
    return payload


@app.get("/api/leads")
def list_leads() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM leads ORDER BY batch_date DESC, icp_score DESC").fetchall()
    leads = [row_to_lead(r) for r in rows]
    return {"leads": leads, "total": len(leads)}


@app.post("/api/leads/generate-daily")
async def generate_daily_leads_endpoint(req: LeadGenerateRequest) -> dict[str, Any]:
    count = max(1, min(25, req.count))
    generated = await generate_daily_maritime_leads(regions=req.regions, count=count)
    now = utc_now()
    with get_conn() as conn:
        for lead in generated:
            conn.execute(
                """
                INSERT OR REPLACE INTO leads (
                    id, batch_date, created_at, company_name, region, country, port_hub,
                    category, headcount_est, monthly_teu_est, icp_score, icp_reasons_json,
                    decision_maker_name, decision_maker_role, linkedin_url, whatsapp_number,
                    whatsapp_link, email, website, outreach_linkedin_dm, outreach_whatsapp_msg,
                    demo_url, status, source_mode
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lead["id"], lead["batch_date"], now, lead["company_name"], lead["region"],
                    lead["country"], lead["port_hub"], lead["category"], lead["headcount_est"],
                    lead["monthly_teu_est"], lead["icp_score"], json.dumps(lead["icp_reasons"]),
                    lead["decision_maker_name"], lead["decision_maker_role"], lead["linkedin_url"],
                    lead.get("whatsapp_number", ""), lead.get("whatsapp_link", ""), lead.get("email", ""),
                    lead.get("website", ""), lead["outreach_linkedin_dm"], lead["outreach_whatsapp_msg"],
                    lead["demo_url"], lead.get("status", "new"), lead.get("source_mode", "curated_port_registry"),
                ),
            )
    log_event(
        "LEADS_GENERATED",
        f"Generated {len(generated)} cookie-free maritime prospects across {', '.join(req.regions)}",
        metadata={"count": len(generated), "regions": req.regions},
    )
    return {"generated_count": len(generated), "leads": generated}


@app.patch("/api/leads/{lead_id}/status")
def update_lead_status(lead_id: str, body: LeadStatusUpdate) -> dict[str, Any]:
    allowed = {"new", "contacted", "replied", "audit_booked", "archived"}
    if body.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(allowed)}")
    with get_conn() as conn:
        conn.execute("UPDATE leads SET status = ? WHERE id = ?", (body.status, lead_id))
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lead not found")
        updated = row_to_lead(row)
    log_event("LEAD_STATUS_UPDATED", f"{updated['company_name']} marked as {body.status}", entity_id=lead_id)
    return {"lead": updated}


@app.get("/api/audit-logs")
def get_audit_logs(limit: int = 100) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return {"events": [row_to_event(r) for r in rows]}


# ── Static Frontend Serving for Single-Container Production Deployments ──
if DIST_DIR.exists():
    assets_dir = DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        candidate = DIST_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(DIST_DIR / "index.html"))
