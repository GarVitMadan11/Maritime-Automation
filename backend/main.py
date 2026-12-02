"""
pyTan Maritime Operations & Lead Intelligence — FastAPI Production Server v2.1
Multi-tenant workspace isolation, real PDF/EML/ZIP extraction, searoute ocean
corridors, ReportLab dispute & audit dossiers, Excel/CSV exports, inbox auto-sync,
and cookie-free daily maritime lead generation.
"""
from __future__ import annotations

import json
import os
import re
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.audit_report import (
    render_batch_audit_pdf,
    run_batch_audit_from_dir,
    run_batch_audit_from_zip,
)
from backend.database import (
    DB_PATH,
    get_conn,
    init_db,
    log_event,
    row_to_event,
    row_to_hitl_action,
    row_to_lead,
    row_to_shipment,
    utc_now,
)
from backend.dispute_pdf import render_dispute_dossier_pdf
from backend.email_outreach import campaign_manager
from backend.exporters import export_shipments_csv, export_shipments_xlsx
from backend.extractor import (
    build_dispute_packet,
    build_whatsapp_chase_payload,
    days_remaining,
    extract_maritime_document,
    validate_iso6346,
)
from backend.gemini_analyst import get_gemini_status
from backend.inbox_worker import get_inbox_config_status, sync_inbox_now
from backend.invoice_auditor import (
    SAMPLE_INVOICE_AUDIT_CSV,
    audit_batch_invoices,
    audit_demurrage_invoice,
    render_cash_recovery_audit_pdf,
    suggest_lead_pricing_quote,
)
from backend.lead_engine import (
    compose_linkedin_connect_note,
    enrich_lead_contact,
    generate_daily_maritime_leads,
    stream_daily_maritime_leads,
)
from backend.maritime_routing import build_routes_geojson
from backend.tariffs import calculate_regional_tariff
from backend.tracking_connector import fetch_live_container_status, get_tracking_provider_status

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
REAL_PDF_DIR = ROOT_DIR / "tests" / "real_pdfs"
DIST_DIR = ROOT_DIR / "dist"


def get_workspace_id(x_workspace_id: str | None = Header(default="default")) -> str:
    raw = (x_workspace_id or "default").strip().lower()
    cleaned = re.sub(r"[^a-z0-9_\-]", "", raw)[:40]
    return cleaned or "default"


class LeadGenerateRequest(BaseModel):
    regions: list[str] = ["All"]
    count: int = 15


class LeadStatusUpdate(BaseModel):
    status: str


class OutreachStartRequest(BaseModel):
    max_emails: int = 50
    delay_seconds: int = 60
    dry_run: bool = True
    region: str = "All"


class BatchEnrichRequest(BaseModel):
    limit: int = 15
    region: str = "All"


class ShipmentPatch(BaseModel):
    container: str | None = None
    deadline: str | None = None
    pod: str | None = None
    equipment_type: str | None = None
    customs_status: str | None = None
    freight_hold: str | None = None
    clear_exceptions: bool = False


class InvoiceAuditRequest(BaseModel):
    container: str
    pod: str = "Savannah (USSAV)"
    equipment_type: str = "40HC"
    discharge_or_avail_date: str
    gate_out_or_return_date: str
    contracted_free_days: int = 4
    carrier_billed_usd: float
    carrier_billed_days: int | None = None
    exclude_weekends: bool = True
    carrier_hold_days: int = 0
    terminal_closed_days: int = 0
    carrier: str = "MAERSK"
    mbl: str = ""
    shipment_id: str | None = None


def _seed_initial_shipments_if_empty(workspace_id: str = "default") -> None:
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT COUNT(*) FROM shipments WHERE workspace_id = ?", (workspace_id,)
        ).fetchone()[0]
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
                    id, workspace_id, created_at, vessel, voyage, container, equipment_type, seal_no,
                    carrier, mbl, hbl, pol, pod, terminal, eta, deadline, deadline_source,
                    free_days, days_left, detention_days_left, daily_tariff_usd, accrued_exposure_usd,
                    customs_status, freight_hold, status, accuracy, failures_json, source_file, raw_excerpt
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    r["id"], workspace_id, now, r["vessel"], r["voyage"], r["container"], r["equipment_type"], r["seal_no"],
                    r["carrier"], r["mbl"], r["hbl"], r["pol"], r["pod"], r["terminal"], r["eta"],
                    r["deadline"], r["deadline_source"], r["free_days"], r["days_left"], r["detention_days_left"],
                    r["daily_tariff_usd"], r["accrued_exposure_usd"], r["customs_status"], r["freight_hold"],
                    r["status"], r["accuracy"], json.dumps(r["failures"]), r["source_file"], "",
                ),
            )
    log_event("SYSTEM_INIT", "Seeded baseline multi-port container ledger", metadata={"count": len(seed_rows)}, workspace_id=workspace_id)


def _insert_shipment_records(records: list[dict[str, Any]], workspace_id: str = "default") -> list[dict[str, Any]]:
    """
    Inserts extracted containers or threads updates directly onto an existing
    matching container record in the same workspace to avoid duplicate rows.
    """
    now = utc_now()
    saved: list[dict[str, Any]] = []
    with get_conn() as conn:
        for r in records:
            existing_row = None
            if r.get("container") and r["container"] != "MISSING_ID":
                existing_row = conn.execute(
                    "SELECT * FROM shipments WHERE workspace_id = ? AND container = ? LIMIT 1",
                    (workspace_id, r["container"]),
                ).fetchone()

            if existing_row:
                ex = row_to_shipment(existing_row)
                rec_id = ex["id"]
                vessel = r["vessel"] if r.get("vessel") and r["vessel"] != "UNASSIGNED VESSEL" else ex["vessel"]
                voyage = r.get("voyage") or ex.get("voyage")
                mbl = r.get("mbl") or ex.get("mbl")
                hbl = r.get("hbl") or ex.get("hbl")
                pol = r.get("pol") or ex.get("pol")
                pod = r["pod"] if r.get("pod") and r["pod"] != "UNKNOWN POD" else ex["pod"]
                eta = r.get("eta") or ex.get("eta")
                deadline = r.get("deadline") or ex.get("deadline")
                dl_source = r.get("deadline_source") if r.get("deadline") else ex.get("deadline_source", "explicit")
                conn.execute(
                    """
                    UPDATE shipments
                    SET vessel = ?, voyage = ?, mbl = ?, hbl = ?, pol = ?, pod = ?,
                        eta = ?, deadline = ?, deadline_source = ?, days_left = ?,
                        daily_tariff_usd = ?, accrued_exposure_usd = ?,
                        status = ?, accuracy = ?, failures_json = ?, source_file = ?
                    WHERE id = ? AND workspace_id = ?
                    """,
                    (
                        vessel, voyage, mbl, hbl, pol, pod, eta, deadline, dl_source,
                        r.get("days_left") if r.get("deadline") else ex.get("days_left"),
                        r.get("daily_tariff_usd", ex.get("daily_tariff_usd", 245)),
                        r.get("accrued_exposure_usd", ex.get("accrued_exposure_usd", 0)),
                        r["status"], r.get("accuracy", 100), json.dumps(r.get("failures", [])),
                        r.get("source_file") or ex.get("source_file"),
                        rec_id, workspace_id,
                    ),
                )
                r_copy = dict(r)
                r_copy.update({"id": rec_id, "workspace_id": workspace_id, "created_at": ex["created_at"], "threaded_update": True})
                saved.append(r_copy)
                continue

            rec_id = r["id"] if workspace_id == "default" else f"{workspace_id[:6].upper()}-{r['id']}"
            conn.execute(
                """
                INSERT OR REPLACE INTO shipments (
                    id, workspace_id, created_at, vessel, voyage, container, equipment_type, seal_no,
                    carrier, mbl, hbl, pol, pod, terminal, eta, deadline, deadline_source,
                    free_days, days_left, detention_days_left, daily_tariff_usd, accrued_exposure_usd,
                    customs_status, freight_hold, status, accuracy, failures_json, source_file, raw_excerpt
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec_id, workspace_id, now, r["vessel"], r.get("voyage"), r["container"], r.get("equipment_type", "40HC"),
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
            r_copy["id"] = rec_id
            r_copy["workspace_id"] = workspace_id
            r_copy["created_at"] = now
            r_copy["threaded_update"] = False
            saved.append(r_copy)
    return saved


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _seed_initial_shipments_if_empty("default")
    yield


app = FastAPI(
    title="pyTan Maritime Demurrage Shield & Lead Engine",
    version="2.1.0",
    description="Multi-tenant maritime document intelligence, dual-clock demurrage/detention engine, batch ZIP leakage audits, Excel/CSV exports, inbox auto-sync, and cookie-free daily lead generation.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


@app.get("/api/health")
def health(workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    load_dotenv(ROOT_DIR / ".env", override=True)
    real_pdfs = sorted([p.name for p in REAL_PDF_DIR.glob("*.pdf")]) if REAL_PDF_DIR.exists() else []
    with get_conn() as conn:
        s_count = conn.execute("SELECT COUNT(*) FROM shipments WHERE workspace_id = ?", (workspace_id,)).fetchone()[0]
        l_count = conn.execute("SELECT COUNT(*) FROM leads WHERE workspace_id = ?", (workspace_id,)).fetchone()[0]
        e_count = conn.execute("SELECT COUNT(*) FROM audit_events WHERE workspace_id = ?", (workspace_id,)).fetchone()[0]
        workspaces = [r[0] for r in conn.execute("SELECT DISTINCT workspace_id FROM shipments ORDER BY workspace_id").fetchall()]
    return {
        "status": "operational",
        "version": "2.1.0",
        "workspace_id": workspace_id,
        "workspaces": sorted(set(["default", *workspaces])),
        "database": str(DB_PATH.name),
        "shipments_count": s_count,
        "leads_count": l_count,
        "audit_events_count": e_count,
        "serper_live_enabled": bool(os.environ.get("SERPER_API_KEY")),
        "gemini": get_gemini_status(),
        "linkedin_cookies_used": False,
        "inbox": get_inbox_config_status(),
        "tracking": get_tracking_provider_status(),
        "real_test_pdfs": real_pdfs,
    }


def _enrich_shipment(s: dict[str, Any]) -> dict[str, Any]:
    d_left = days_remaining(s.get("deadline"))
    overdue = abs(d_left) if (d_left is not None and d_left < 0) else 0
    s["days_left"] = d_left
    s["tariff_info"] = calculate_regional_tariff(s.get("pod"), s.get("equipment_type"), days_overdue=overdue)
    return s


@app.get("/api/shipments")
def list_shipments(workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM shipments WHERE workspace_id = ? ORDER BY created_at DESC", (workspace_id,)
        ).fetchall()
    shipments = [_enrich_shipment(row_to_shipment(r)) for r in rows]
    return {"workspace_id": workspace_id, "shipments": shipments, "analytics": _compute_analytics(shipments)}


@app.get("/api/shipments/export.csv")
def export_csv(workspace_id: str = Depends(get_workspace_id)) -> Response:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM shipments WHERE workspace_id = ? ORDER BY created_at DESC", (workspace_id,)
        ).fetchall()
    data = export_shipments_csv([row_to_shipment(r) for r in rows])
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="pytan_ledger_{workspace_id}.csv"'},
    )


@app.get("/api/shipments/export.xlsx")
def export_xlsx(workspace_id: str = Depends(get_workspace_id)) -> Response:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM shipments WHERE workspace_id = ? ORDER BY created_at DESC", (workspace_id,)
        ).fetchall()
    data = export_shipments_xlsx([row_to_shipment(r) for r in rows], workspace_id=workspace_id)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="pytan_ledger_{workspace_id}.xlsx"'},
    )


@app.get("/api/routes")
def get_maritime_routes(workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM shipments WHERE workspace_id = ? ORDER BY created_at DESC", (workspace_id,)
        ).fetchall()
    return build_routes_geojson([row_to_shipment(r) for r in rows])


@app.post("/api/shipments/upload")
async def upload_document(
    file: UploadFile = File(...),
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty file uploaded")
    extracted = extract_maritime_document(file.filename or "document.pdf", raw_bytes)
    saved = _insert_shipment_records(extracted["records"], workspace_id=workspace_id)
    log_event(
        "DOCUMENT_INGESTED",
        f"Parsed {extracted['filename']} ({extracted['page_count']}p) → {len(saved)} container(s)",
        entity_id=saved[0]["id"] if saved else None,
        metadata={"vessel": extracted["vessel"], "pod": extracted["pod"], "mbl": extracted["mbl"]},
        workspace_id=workspace_id,
    )
    return {"extraction": extracted, "saved_records": saved}


@app.post("/api/shipments/test-real-pdf/{filename}")
def test_real_pdf(filename: str, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    safe_name = Path(filename).name
    target = REAL_PDF_DIR / safe_name
    if not target.exists() or target.suffix.lower() != ".pdf":
        raise HTTPException(status_code=404, detail=f"Real PDF '{safe_name}' not found")
    extracted = extract_maritime_document(safe_name, target.read_bytes())
    saved = _insert_shipment_records(extracted["records"], workspace_id=workspace_id)
    log_event(
        "REAL_PDF_VERIFIED",
        f"Audited real carrier PDF '{safe_name}' → {len(saved)} container record(s)",
        entity_id=saved[0]["id"] if saved else None,
        metadata={"vessel": extracted["vessel"], "pod": extracted["pod"], "deadline_source": extracted["deadline_source"]},
        workspace_id=workspace_id,
    )
    return {"extraction": extracted, "saved_records": saved}


@app.patch("/api/shipments/{shipment_id}")
def patch_shipment(
    shipment_id: str,
    body: ShipmentPatch,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        cur = row_to_shipment(row)

        new_container = (body.container or cur["container"]).strip().upper()
        new_deadline = body.deadline if body.deadline is not None else cur.get("deadline")
        if new_deadline == "":
            new_deadline = None
        new_pod = (body.pod or cur["pod"]).strip()
        new_eq = (body.equipment_type or cur.get("equipment_type") or "40HC").strip().upper()
        new_customs = body.customs_status or cur.get("customs_status") or "cleared"
        new_hold = body.freight_hold or cur.get("freight_hold") or "released"

        failures: list[str] = []
        iso = validate_iso6346(new_container)
        if not iso["valid"] and not body.clear_exceptions:
            failures.append(iso["reason"])
        if not new_deadline and not body.clear_exceptions:
            failures.append("Free storage end date is missing")

        d_left = days_remaining(new_deadline)
        overdue = abs(d_left) if (d_left is not None and d_left < 0) else 0
        tariff = calculate_regional_tariff(new_pod, new_eq, days_overdue=overdue)

        if failures:
            new_status = "exception"
        elif d_left is not None and d_left <= 2:
            new_status = "critical"
        elif d_left is not None and d_left <= 4:
            new_status = "urgent"
        else:
            new_status = "clean"

        conn.execute(
            """
            UPDATE shipments
            SET container = ?, deadline = ?, deadline_source = 'operator_verified',
                pod = ?, equipment_type = ?, days_left = ?, daily_tariff_usd = ?,
                accrued_exposure_usd = ?, customs_status = ?, freight_hold = ?,
                status = ?, accuracy = ?, failures_json = ?
            WHERE id = ? AND workspace_id = ?
            """,
            (
                new_container, new_deadline, new_pod, new_eq, d_left,
                tariff["daily_rate_usd"], tariff["accrued_usd"], new_customs, new_hold,
                new_status, 100 if not failures else 65, json.dumps(failures),
                shipment_id, workspace_id,
            ),
        )
        updated = _enrich_shipment(
            row_to_shipment(
                conn.execute("SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)).fetchone()
            )
        )
    log_event("OPERATOR_UPDATED", f"Operator updated {updated['container']} (LFD: {updated['deadline'] or 'none'})", entity_id=shipment_id, workspace_id=workspace_id)
    return {"shipment": updated}


@app.post("/api/shipments/{shipment_id}/sync-tracking")
async def sync_container_tracking(
    shipment_id: str,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        shipment = row_to_shipment(row)
    result = await fetch_live_container_status(shipment["container"], shipment.get("carrier"))
    log_event("TRACKING_SYNC", f"Checked live tracking for {shipment['container']} ({result['provider']})", entity_id=shipment_id, workspace_id=workspace_id)
    return result


@app.patch("/api/shipments/{shipment_id}/resolve")
def resolve_shipment(shipment_id: str, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        conn.execute(
            """
            UPDATE shipments
            SET status = 'clean', accuracy = 100, failures_json = '[]',
                customs_status = 'cleared', freight_hold = 'released'
            WHERE id = ? AND workspace_id = ?
            """,
            (shipment_id, workspace_id),
        )
        updated = row_to_shipment(
            conn.execute("SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)).fetchone()
        )
    log_event("EXCEPTION_RESOLVED", f"Compliance officer cleared {updated['container']}", entity_id=shipment_id, workspace_id=workspace_id)
    return {"shipment": updated}


@app.delete("/api/shipments/{shipment_id}")
def delete_shipment(shipment_id: str, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute("DELETE FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id))
    log_event("RECORD_REMOVED", f"Archived shipment {shipment_id}", entity_id=shipment_id, workspace_id=workspace_id)
    return {"deleted": shipment_id}


@app.get("/api/shipments/{shipment_id}/dispute-pdf")
def download_dispute_pdf(shipment_id: str, workspace_id: str = Depends(get_workspace_id)) -> Response:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        shipment = row_to_shipment(row)
        conn.execute("UPDATE shipments SET dispute_generated_at = ? WHERE id = ?", (utc_now(), shipment_id))
    pdf_bytes = render_dispute_dossier_pdf(shipment)
    log_event("DISPUTE_PDF_EXPORTED", f"Exported formal dispute dossier PDF for {shipment['container']}", entity_id=shipment_id, workspace_id=workspace_id)
    filename = f"Dispute_Dossier_{shipment['container']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/shipments/{shipment_id}/dispute-packet")
def generate_dispute(shipment_id: str, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        shipment = row_to_shipment(row)
        conn.execute("UPDATE shipments SET dispute_generated_at = ? WHERE id = ?", (utc_now(), shipment_id))
    packet = build_dispute_packet(shipment)
    log_event("DISPUTE_GENERATED", f"Generated carrier dispute dossier for {shipment['container']}", entity_id=shipment_id, workspace_id=workspace_id)
    return packet


@app.post("/api/shipments/{shipment_id}/whatsapp-chase")
def whatsapp_chase(shipment_id: str, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM shipments WHERE id = ? AND workspace_id = ?", (shipment_id, workspace_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Shipment not found")
        shipment = row_to_shipment(row)
        conn.execute("UPDATE shipments SET whatsapp_chased_at = ? WHERE id = ?", (utc_now(), shipment_id))
    payload = build_whatsapp_chase_payload(shipment)
    log_event("WHATSAPP_CHASE", f"Prepared WhatsApp drayage dispatch alert for {shipment['container']}", entity_id=shipment_id, workspace_id=workspace_id)
    return payload


def _sync_hitl_actions_for_workspace(workspace_id: str) -> None:
    """Generates pending Human-in-the-Loop action drafts for high-risk shipments."""
    now = utc_now()
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM shipments WHERE workspace_id = ? ORDER BY created_at DESC",
            (workspace_id,),
        ).fetchall()
        for r in rows:
            s = _enrich_shipment(row_to_shipment(r))
            d_left = s.get("days_left")
            customs = s.get("customs_status", "cleared")
            hold = s.get("freight_hold", "released")

            draft_type = None
            recipient = ""
            title = ""
            subject = ""
            body = ""
            channel_url = ""
            urgency = "high"

            if s["status"] == "exception" or (d_left is not None and d_left < 0):
                if customs != "cleared" or hold != "released":
                    draft_type = "HOLD_ESCALATION"
                    recipient = f"{s['carrier']} Release / Customs Broker"
                    title = f"Resolve Hold blocking {s['container']}"
                    subject = f"URGENT RELEASE ESCALATION — {s['container']} | MBL {s.get('mbl') or 'N/A'}"
                    body = (
                        f"Hi Team,\n\nContainer {s['container']} ({s['vessel']} @ {s['pod']}) has customs='{customs}' "
                        f"and carrier release='{hold}'. Daily demurrage exposure is ${s['daily_tariff_usd']}/day.\n"
                        f"Please confirm clearance/DO release immediately so drayage pickup can be scheduled."
                    )
                    channel_url = f"mailto:?subject={quote(subject)}&body={quote(body)}"
                else:
                    pkt = build_dispute_packet(s)
                    draft_type = "OSRA_WAIVER_DISPUTE"
                    recipient = f"{s['carrier']} Disputes Desk"
                    title = f"Carrier Waiver / LFD Verification — {s['container']}"
                    subject = pkt["subject"]
                    body = pkt["body"]
                    channel_url = f"mailto:?subject={quote(subject)}&body={quote(body)}"
                urgency = "critical"
            elif d_left is not None and d_left <= 3:
                wa = build_whatsapp_chase_payload(s)
                draft_type = "DRAYAGE_DISPATCH"
                recipient = f"Drayage Dispatch ({s['pod'].split('(')[0].strip()})"
                title = f"Dispatch Pickup ({d_left}d to LFD) — {s['container']}"
                subject = f"Drayage Priority Dispatch — {s['container']}"
                body = wa["message"]
                channel_url = wa["whatsapp_url"]
                urgency = "critical" if d_left <= 1 else "high"

            if not draft_type:
                continue

            action_id = f"HITL-{workspace_id[:6].upper()}-{s['container']}-{draft_type}"
            conn.execute(
                """
                INSERT OR IGNORE INTO hitl_actions (
                    id, workspace_id, shipment_id, container, action_type, recipient,
                    title, subject, draft_body, channel_url, urgency, exposure_usd, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    action_id, workspace_id, s["id"], s["container"], draft_type, recipient,
                    title, subject, body, channel_url, urgency,
                    int((s["daily_tariff_usd"] * 3) + s.get("accrued_exposure_usd", 0)),
                    now,
                ),
            )


@app.get("/api/hitl/actions")
def list_hitl_actions(workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    _sync_hitl_actions_for_workspace(workspace_id)
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM hitl_actions
            WHERE workspace_id = ? AND status != 'dismissed'
            ORDER BY CASE status WHEN 'pending' THEN 1 ELSE 2 END,
                     CASE urgency WHEN 'critical' THEN 1 WHEN 'high' THEN 2 ELSE 3 END,
                     created_at DESC
            LIMIT 40
            """,
            (workspace_id,),
        ).fetchall()
    actions = [row_to_hitl_action(r) for r in rows]
    pending_count = sum(1 for a in actions if a["status"] == "pending")
    return {"actions": actions, "pending_count": pending_count}


@app.post("/api/hitl/actions/{action_id}/approve")
def approve_hitl_action(action_id: str, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    now = utc_now()
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM hitl_actions WHERE id = ? AND workspace_id = ?",
            (action_id, workspace_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="HITL action not found")
        conn.execute(
            "UPDATE hitl_actions SET status = 'approved', approved_at = ? WHERE id = ? AND workspace_id = ?",
            (now, action_id, workspace_id),
        )
        updated = row_to_hitl_action(
            conn.execute("SELECT * FROM hitl_actions WHERE id = ?", (action_id,)).fetchone()
        )
    log_event(
        "HITL_APPROVED",
        f"Operator approved {updated['action_type']} for {updated['container']} -> {updated['recipient']}",
        entity_id=updated.get("shipment_id") or action_id,
        workspace_id=workspace_id,
    )
    return {"action": updated}


@app.post("/api/hitl/actions/{action_id}/dismiss")
def dismiss_hitl_action(action_id: str, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        conn.execute(
            "UPDATE hitl_actions SET status = 'dismissed' WHERE id = ? AND workspace_id = ?",
            (action_id, workspace_id),
        )
    return {"dismissed": action_id}


@app.post("/api/shipments/audit-invoice")
def audit_carrier_invoice(
    req: InvoiceAuditRequest,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    try:
        result = audit_demurrage_invoice(
            container=req.container,
            pod=req.pod,
            equipment_type=req.equipment_type,
            discharge_or_avail_date=req.discharge_or_avail_date,
            gate_out_or_return_date=req.gate_out_or_return_date,
            contracted_free_days=req.contracted_free_days,
            carrier_billed_usd=req.carrier_billed_usd,
            carrier_billed_days=req.carrier_billed_days,
            exclude_weekends=req.exclude_weekends,
            carrier_hold_days=req.carrier_hold_days,
            terminal_closed_days=req.terminal_closed_days,
            carrier=req.carrier,
            mbl=req.mbl,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if result["verdict"] == "OVERCHARGE_DETECTED":
        action_id = f"HITL-{workspace_id[:6].upper()}-{result['container']}-INVOICE_CREDIT"
        now = utc_now()
        with get_conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO hitl_actions (
                    id, workspace_id, shipment_id, container, action_type, recipient,
                    title, subject, draft_body, channel_url, urgency, exposure_usd, status, created_at
                ) VALUES (?, ?, ?, ?, 'CARRIER_CREDIT_DISPUTE', ?, ?, ?, ?, ?, 'critical', ?, 'pending', ?)
                """,
                (
                    action_id,
                    workspace_id,
                    req.shipment_id,
                    result["container"],
                    f"{result['carrier']} Billing Disputes",
                    f"Recover ${result['overcharge_usd']:,.2f} Overcharge — {result['container']}",
                    result["dispute_subject"],
                    result["dispute_body"],
                    f"mailto:?subject={quote(result['dispute_subject'])}&body={quote(result['dispute_body'])}",
                    round(result["overcharge_usd"]),
                    now,
                ),
            )
    log_event(
        "INVOICE_AUDITED",
        f"Audited D&D invoice for {result['container']}: billed ${result['carrier_billed_usd']:,.2f} vs rightful ${result['rightful_usd']:,.2f} ({result['verdict']})",
        entity_id=req.shipment_id or result["container"],
        metadata={"overcharge_usd": result["overcharge_usd"]},
        workspace_id=workspace_id,
    )
    return result


# ── Batch ZIP 7-Day Historical Leakage Audit Endpoints ──
@app.post("/api/audit/batch")
async def batch_audit_zip(
    file: UploadFile = File(...),
    client_name: str = Form(default="Prospective Maritime Client"),
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty ZIP archive")
    audit = run_batch_audit_from_zip(raw, client_name=client_name)
    log_event(
        "BATCH_AUDIT_RUN",
        f"Ran 7-Day Leakage Audit for {client_name}: {audit['documents_audited']} docs, {audit['containers_detected']} boxes",
        workspace_id=workspace_id,
    )
    return {k: v for k, v in audit.items() if k != "records"}


@app.post("/api/audit/batch-pdf")
async def batch_audit_zip_pdf(
    file: UploadFile = File(...),
    client_name: str = Form(default="Prospective Maritime Client"),
    workspace_id: str = Depends(get_workspace_id),
) -> Response:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty ZIP archive")
    audit = run_batch_audit_from_zip(raw, client_name=client_name)
    pdf_bytes = render_batch_audit_pdf(audit)
    log_event("BATCH_AUDIT_PDF", f"Exported Leakage Audit PDF for {client_name}", workspace_id=workspace_id)
    safe_client = re.sub(r"[^A-Za-z0-9_\-]", "_", client_name)[:30] or "Client"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Leakage_Audit_{safe_client}.pdf"'},
    )


@app.get("/api/audit/demo-pdf")
def demo_batch_audit_pdf(client_name: str = "Demo Freight Forwarder", workspace_id: str = Depends(get_workspace_id)) -> Response:
    audit = run_batch_audit_from_dir(REAL_PDF_DIR, client_name=client_name)
    pdf_bytes = render_batch_audit_pdf(audit)
    log_event("DEMO_AUDIT_PDF", f"Generated sample Leakage Audit PDF from real carrier PDFs for {client_name}", workspace_id=workspace_id)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="pyTan_7Day_Leakage_Audit_Demo.pdf"'},
    )


@app.get("/api/audit/sample-invoices.csv")
def sample_invoices_csv() -> Response:
    return Response(
        content=SAMPLE_INVOICE_AUDIT_CSV,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sample_carrier_invoices.csv"'},
    )


@app.post("/api/audit/invoices-batch")
async def batch_audit_invoices_json(
    file: UploadFile = File(...),
    client_name: str = Form(default="Prospective Maritime Client"),
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty spreadsheet uploaded")
    try:
        audit = audit_batch_invoices(file.filename or "invoices.csv", raw, client_name=client_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    log_event(
        "INVOICE_BATCH_AUDITED",
        f"Batch-audited {audit['invoices_audited']} D&D bills for {client_name}: ${audit['total_overcharge_usd']:,.2f} recoverable",
        workspace_id=workspace_id,
    )
    return audit


@app.post("/api/audit/invoices-batch-pdf")
async def batch_audit_invoices_pdf(
    file: UploadFile = File(...),
    client_name: str = Form(default="Prospective Maritime Client"),
    workspace_id: str = Depends(get_workspace_id),
) -> Response:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty spreadsheet uploaded")
    try:
        audit = audit_batch_invoices(file.filename or "invoices.csv", raw, client_name=client_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    pdf_bytes = render_cash_recovery_audit_pdf(audit)
    log_event(
        "INVOICE_RECOVERY_PDF",
        f"Exported Cash-Recovery Audit PDF for {client_name} (${audit['total_overcharge_usd']:,.2f})",
        workspace_id=workspace_id,
    )
    safe_client = re.sub(r"[^A-Za-z0-9_\-]", "_", client_name)[:30] or "Client"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Cash_Recovery_Audit_{safe_client}.pdf"'},
    )


# ── Live Shared-Inbox Auto-Ingestion Endpoints ──
@app.get("/api/inbox/status")
def inbox_status() -> dict[str, Any]:
    return get_inbox_config_status()


@app.post("/api/inbox/sync")
async def inbox_sync(workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    result = await sync_inbox_now(max_emails=10)
    saved_total = 0
    for ext in result.get("extractions", []):
        saved = _insert_shipment_records(ext["records"], workspace_id=workspace_id)
        saved_total += len(saved)
    if saved_total > 0:
        log_event("INBOX_SYNCED", f"Auto-ingested {saved_total} container(s) from {result['provider']}", workspace_id=workspace_id)
    return {
        "status": result["status"],
        "provider": result["provider"],
        "documents_ingested": result["documents_ingested"],
        "containers_saved": saved_total,
        "message": result.get("message", f"Synced {saved_total} container(s) cleanly."),
    }


def _upsert_lead(conn: Any, lead: dict[str, Any], workspace_id: str, now: str) -> str:
    lead_id = lead["id"] if workspace_id == "default" else f"{workspace_id[:6].upper()}-{lead['id']}"
    conn.execute(
        """
        INSERT OR REPLACE INTO leads (
            id, workspace_id, batch_date, created_at, company_name, region, country, port_hub,
            category, headcount_est, monthly_teu_est, icp_score, icp_reasons_json,
            decision_maker_name, decision_maker_role, linkedin_url, whatsapp_number,
            whatsapp_link, email, website, outreach_linkedin_dm, linkedin_connect_note,
            outreach_whatsapp_msg, demo_url, status, source_mode,
            verdict, mx_valid, maritime_verified, buying_signals_json, reject_reason,
            operator_type, estimated_size, pain_thesis, recommended_channel,
            cold_email_subject, cold_email_body, ai_verified
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            lead_id, workspace_id, lead["batch_date"], now, lead["company_name"], lead["region"],
            lead["country"], lead["port_hub"], lead["category"], lead["headcount_est"],
            lead["monthly_teu_est"], lead["icp_score"], json.dumps(lead.get("icp_reasons", [])),
            lead["decision_maker_name"], lead["decision_maker_role"], lead["linkedin_url"],
            lead.get("whatsapp_number", ""), lead.get("whatsapp_link", ""), lead.get("email", ""),
            lead.get("website", ""), lead["outreach_linkedin_dm"], lead.get("linkedin_connect_note", ""),
            lead["outreach_whatsapp_msg"], lead["demo_url"], lead.get("status", "new"),
            lead.get("source_mode", "curated_port_registry"),
            lead.get("verdict", "NEEDS_REVIEW"),
            1 if lead.get("mx_valid") else 0,
            1 if lead.get("maritime_verified") else 0,
            json.dumps(lead.get("buying_signals", [])),
            lead.get("reject_reason", ""),
            lead.get("operator_type", ""),
            lead.get("estimated_size", ""),
            lead.get("pain_thesis", ""),
            lead.get("recommended_channel", "LINKEDIN_FIRST"),
            lead.get("cold_email_subject", ""),
            lead.get("cold_email_body", ""),
            1 if lead.get("ai_verified") else 0,
        ),
    )
    lead["id"] = lead_id
    return lead_id


def _apply_enrichment_to_db(conn: Any, lead_id: str, workspace_id: str, res: dict[str, Any], auto_archive_rejected: bool = True) -> None:
    next_status_sql = ", status = 'archived'" if (auto_archive_rejected and res.get("verdict") == "REJECTED") else ""
    conn.execute(
        f"""
        UPDATE leads
        SET decision_maker_name = COALESCE(NULLIF(?, ''), decision_maker_name),
            decision_maker_role = COALESCE(NULLIF(?, ''), decision_maker_role),
            company_name = COALESCE(NULLIF(?, ''), company_name),
            website = ?, whatsapp_number = ?, whatsapp_link = ?, email = ?,
            mx_valid = ?, maritime_verified = ?, buying_signals_json = ?,
            verdict = ?, icp_score = ?, reject_reason = ?,
            operator_type = ?, estimated_size = ?, pain_thesis = ?,
            recommended_channel = ?, ai_verified = ?,
            linkedin_connect_note = COALESCE(NULLIF(?, ''), linkedin_connect_note),
            outreach_linkedin_dm = COALESCE(NULLIF(?, ''), outreach_linkedin_dm),
            outreach_whatsapp_msg = COALESCE(NULLIF(?, ''), outreach_whatsapp_msg),
            cold_email_subject = COALESCE(NULLIF(?, ''), cold_email_subject),
            cold_email_body = COALESCE(NULLIF(?, ''), cold_email_body)
            {next_status_sql}
        WHERE id = ? AND workspace_id = ?
        """,
        (
            res.get("decision_maker_name", ""),
            res.get("decision_maker_role", ""),
            res.get("company_name", ""),
            res.get("website", ""),
            res.get("whatsapp_number", ""),
            res.get("whatsapp_link", ""),
            res.get("email", ""),
            1 if res.get("mx_valid") else 0,
            1 if res.get("maritime_verified") else 0,
            json.dumps(res.get("buying_signals", [])),
            res.get("verdict", "NEEDS_REVIEW"),
            res.get("icp_score", 60),
            res.get("reject_reason", ""),
            res.get("operator_type", ""),
            res.get("estimated_size", ""),
            res.get("pain_thesis", ""),
            res.get("recommended_channel", "LINKEDIN_FIRST"),
            1 if res.get("ai_verified") else 0,
            res.get("linkedin_connect_note", ""),
            res.get("outreach_linkedin_dm", ""),
            res.get("outreach_whatsapp_msg", ""),
            res.get("cold_email_subject", ""),
            res.get("cold_email_body", ""),
            lead_id,
            workspace_id,
        ),
    )


# ── Cookie-Free Daily Lead Engine Endpoints ──
@app.get("/api/leads")
def list_leads(workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM leads
            WHERE workspace_id = ?
            ORDER BY CASE verdict WHEN 'AUTO_SEND_READY' THEN 1 WHEN 'LINKEDIN_READY' THEN 2 WHEN 'NEEDS_REVIEW' THEN 3 ELSE 4 END,
                     icp_score DESC, batch_date DESC
            """,
            (workspace_id,),
        ).fetchall()
    leads = []
    for r in rows:
        lead = row_to_lead(r)
        if not lead.get("linkedin_connect_note"):
            lead["linkedin_connect_note"] = compose_linkedin_connect_note(
                lead.get("decision_maker_name", ""),
                lead.get("company_name", ""),
                lead.get("port_hub", ""),
                max_chars=200,
            )
        lead["suggested_quote"] = suggest_lead_pricing_quote(
            region=lead.get("region"),
            estimated_size=lead.get("estimated_size"),
            operator_type=lead.get("operator_type"),
            icp_score=lead.get("icp_score") or 80,
        )
        leads.append(lead)
    return {"leads": leads, "total": len(leads)}


@app.get("/api/leads/export.csv")
def export_leads_csv(workspace_id: str = Depends(get_workspace_id)) -> Response:
    import csv
    import io

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM leads WHERE workspace_id = ? AND status != 'archived' AND verdict != 'REJECTED' ORDER BY icp_score DESC",
            (workspace_id,),
        ).fetchall()
    leads = [row_to_lead(r) for r in rows]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Verdict", "ICP Score", "Batch Date", "Region", "Port Hub", "Company", "Operator Type",
        "Decision Maker", "Role", "LinkedIn URL", "Phone / WhatsApp", "Email", "MX Valid",
        "Website", "Pain Thesis", "Status", "LinkedIn Connect Note (<=200c)", "LinkedIn Follow-up DM", "WhatsApp Script",
    ])
    for l in leads:
        note = l.get("linkedin_connect_note") or compose_linkedin_connect_note(
            l.get("decision_maker_name", ""), l.get("company_name", ""), l.get("port_hub", ""), 200
        )
        writer.writerow([
            l.get("verdict", ""), l["icp_score"], l["batch_date"], l["region"], l["port_hub"], l["company_name"],
            l.get("operator_type", ""), l["decision_maker_name"], l["decision_maker_role"],
            l["linkedin_url"], l.get("whatsapp_number", ""), l.get("email", ""), l.get("mx_valid", False),
            l.get("website", ""), l.get("pain_thesis", ""), l["status"], note, l["outreach_linkedin_dm"], l["outreach_whatsapp_msg"],
        ])
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pytan_maritime_leads.csv"'},
    )


@app.get("/api/leads/generate-stream")
async def generate_leads_stream(
    regions: str = "All",
    count: int = 15,
    workspace_id: str = Depends(get_workspace_id),
) -> StreamingResponse:
    """Server-Sent Events endpoint streaming live progress (x/15 extracted) + each verified lead."""
    target = max(1, min(25, count))
    region_list = [r.strip() for r in regions.split(",") if r.strip()] or ["All"]

    with get_conn() as conn:
        existing_urls = {
            r[0] for r in conn.execute(
                "SELECT linkedin_url FROM leads WHERE workspace_id = ?", (workspace_id,)
            ).fetchall()
            if r[0]
        }

    async def event_gen():
        saved_count = 0
        async for ev in stream_daily_maritime_leads(regions=region_list, count=target, exclude_urls=existing_urls):
            if ev["type"] == "lead":
                lead = ev["lead"]
                now = utc_now()
                with get_conn() as conn:
                    _upsert_lead(conn, lead, workspace_id, now)
                saved_count += 1
            elif ev["type"] == "done" and saved_count > 0:
                log_event(
                    "LEADS_GENERATED",
                    f"Streamed {saved_count} Gemini-verified maritime prospects across {', '.join(region_list)}",
                    metadata={"count": saved_count, "regions": region_list},
                    workspace_id=workspace_id,
                )
            yield f"data: {json.dumps(ev)}\n\n"

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/leads/generate-daily")
async def generate_daily_leads_endpoint(
    req: LeadGenerateRequest,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    count = max(1, min(25, req.count))
    with get_conn() as conn:
        existing_urls = {
            r[0] for r in conn.execute(
                "SELECT linkedin_url FROM leads WHERE workspace_id = ?", (workspace_id,)
            ).fetchall()
            if r[0]
        }
    generated = await generate_daily_maritime_leads(
        regions=req.regions, count=count, exclude_urls=existing_urls
    )
    now = utc_now()
    with get_conn() as conn:
        for lead in generated:
            _upsert_lead(conn, lead, workspace_id, now)
    log_event(
        "LEADS_GENERATED",
        f"Generated {len(generated)} Gemini-verified maritime prospects across {', '.join(req.regions)}",
        metadata={"count": len(generated), "regions": req.regions},
        workspace_id=workspace_id,
    )
    return {"generated_count": len(generated), "leads": generated}


@app.post("/api/leads/reverify-all")
async def reverify_all_leads(
    limit: int = 30,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    """Audits existing leads through Gemini 3.8 Flash + Website + DNS MX verification."""
    import asyncio

    cap = max(1, min(100, limit))
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM leads
            WHERE workspace_id = ? AND status != 'archived'
              AND (ai_verified = 0 OR verdict = 'NEEDS_REVIEW')
            ORDER BY icp_score DESC
            LIMIT ?
            """,
            (workspace_id, cap),
        ).fetchall()
    targets = [row_to_lead(r) for r in rows]
    if not targets:
        return {"audited": 0, "ready": 0, "rejected": 0, "message": "All active leads are already AI-verified."}

    results = await asyncio.gather(*(enrich_lead_contact(l, use_gemini=True) for l in targets), return_exceptions=True)
    ready = 0
    rejected = 0
    auto_email = 0
    with get_conn() as conn:
        for lead, res in zip(targets, results):
            if isinstance(res, Exception):
                continue
            _apply_enrichment_to_db(conn, lead["id"], workspace_id, res, auto_archive_rejected=True)
            v = res.get("verdict")
            if v == "REJECTED":
                rejected += 1
            elif v in {"AUTO_SEND_READY", "LINKEDIN_READY"}:
                ready += 1
                if v == "AUTO_SEND_READY":
                    auto_email += 1
    log_event(
        "LEADS_AI_AUDITED",
        f"Audited {len(targets)} leads: {ready} Ready ({auto_email} Email+LI), {rejected} Rejected",
        workspace_id=workspace_id,
    )
    return {
        "audited": len(targets),
        "ready": ready,
        "auto_email_ready": auto_email,
        "rejected": rejected,
        "message": f"Audited {len(targets)} leads → {ready} Ready to Message ({auto_email} with MX email), {rejected} Rejected & hidden.",
    }


@app.post("/api/leads/enrich-batch")
async def enrich_leads_batch(
    req: BatchEnrichRequest,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    import asyncio

    cap = max(1, min(25, req.limit))
    with get_conn() as conn:
        if req.region and req.region != "All":
            rows = conn.execute(
                """
                SELECT * FROM leads
                WHERE workspace_id = ? AND status != 'archived' AND verdict != 'REJECTED'
                  AND (email IS NULL OR email = '' OR ai_verified = 0)
                  AND region = ?
                ORDER BY icp_score DESC
                LIMIT ?
                """,
                (workspace_id, req.region, cap),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM leads
                WHERE workspace_id = ? AND status != 'archived' AND verdict != 'REJECTED'
                  AND (email IS NULL OR email = '' OR ai_verified = 0)
                ORDER BY icp_score DESC
                LIMIT ?
                """,
                (workspace_id, cap),
            ).fetchall()
    targets = [row_to_lead(r) for r in rows]
    if not targets:
        return {"scanned": 0, "emails_found": 0, "phones_found": 0, "message": "All active leads already verified."}

    results = await asyncio.gather(*(enrich_lead_contact(l, use_gemini=True) for l in targets), return_exceptions=True)
    emails_found = 0
    phones_found = 0
    with get_conn() as conn:
        for lead, res in zip(targets, results):
            if isinstance(res, Exception) or not res.get("enriched"):
                continue
            if res.get("email"):
                emails_found += 1
            if res.get("whatsapp_number"):
                phones_found += 1
            _apply_enrichment_to_db(conn, lead["id"], workspace_id, res, auto_archive_rejected=True)
    log_event(
        "BATCH_ENRICHED",
        f"Gemini-verified {len(targets)} leads → {emails_found} MX-valid email(s), {phones_found} phone(s)",
        workspace_id=workspace_id,
    )
    return {
        "scanned": len(targets),
        "emails_found": emails_found,
        "phones_found": phones_found,
        "message": f"Verified {len(targets)} companies: {emails_found} MX-valid email(s) & {phones_found} phone(s).",
    }


@app.get("/api/outreach/status")
def outreach_status(workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        ready = conn.execute(
            """
            SELECT COUNT(*) FROM leads
            WHERE workspace_id = ? AND status != 'archived' AND COALESCE(verdict, 'NEEDS_REVIEW') != 'REJECTED'
              AND (emailed_at IS NULL OR emailed_at = '')
              AND COALESCE(unsubscribed, 0) = 0
              AND email IS NOT NULL AND email != ''
            """,
            (workspace_id,),
        ).fetchone()[0]
    return {**campaign_manager.get_status(), "ready_email_count": ready}


@app.post("/api/outreach/start")
async def outreach_start(
    req: OutreachStartRequest,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    return campaign_manager.start(
        workspace_id=workspace_id,
        max_emails=req.max_emails,
        delay_seconds=req.delay_seconds,
        dry_run=req.dry_run,
        region=req.region,
    )


@app.post("/api/outreach/stop")
def outreach_stop() -> dict[str, Any]:
    return campaign_manager.stop()


@app.post("/api/leads/{lead_id}/enrich")
async def enrich_lead_endpoint(
    lead_id: str,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM leads WHERE id = ? AND workspace_id = ?", (lead_id, workspace_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lead not found")
        lead = row_to_lead(row)

    enriched = await enrich_lead_contact(lead, use_gemini=True)
    with get_conn() as conn:
        _apply_enrichment_to_db(conn, lead_id, workspace_id, enriched, auto_archive_rejected=False)
        updated = row_to_lead(
            conn.execute("SELECT * FROM leads WHERE id = ? AND workspace_id = ?", (lead_id, workspace_id)).fetchone()
        )
    log_event("LEAD_ENRICHED", f"Gemini-verified {updated['company_name']} [{updated.get('verdict')}]", entity_id=lead_id, workspace_id=workspace_id)
    return {"enriched": True, "message": enriched["message"], "lead": updated}


@app.patch("/api/leads/{lead_id}/status")
def update_lead_status(
    lead_id: str,
    body: LeadStatusUpdate,
    workspace_id: str = Depends(get_workspace_id),
) -> dict[str, Any]:
    allowed = {"new", "connect_sent", "accepted", "contacted", "replied", "audit_booked", "archived"}
    if body.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(allowed)}")
    with get_conn() as conn:
        conn.execute("UPDATE leads SET status = ? WHERE id = ? AND workspace_id = ?", (body.status, lead_id, workspace_id))
        row = conn.execute("SELECT * FROM leads WHERE id = ? AND workspace_id = ?", (lead_id, workspace_id)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Lead not found")
        updated = row_to_lead(row)
    log_event("LEAD_STATUS_UPDATED", f"{updated['company_name']} marked as {body.status}", entity_id=lead_id, workspace_id=workspace_id)
    return {"lead": updated}


@app.get("/api/audit-logs")
def get_audit_logs(limit: int = 100, workspace_id: str = Depends(get_workspace_id)) -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_events WHERE workspace_id = ? ORDER BY id DESC LIMIT ?", (workspace_id, limit)
        ).fetchall()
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
