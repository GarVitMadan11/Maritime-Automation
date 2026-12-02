"""
Verification suite testing pyTan Maritime v2 extractor against REAL online maritime PDFs
and verifying FastAPI endpoints + Cookie-Free Daily Lead Generator.
"""
from pathlib import Path
from fastapi.testclient import TestClient

from backend.extractor import extract_maritime_document, validate_iso6346
from backend.gemini_analyst import get_gemini_status
from backend.lead_engine import (
    _domain_matches_company,
    _is_valid_person_name,
    _pick_best_email,
    compose_linkedin_connect_note,
    compute_lead_verdict,
)
from backend.main import app

REAL_PDF_DIR = Path(__file__).resolve().parent / "real_pdfs"
client = TestClient(app)


def test_real_fresa_arrival_notice_pdf():
    pdf_path = REAL_PDF_DIR / "fresa_arrival_notice.pdf"
    assert pdf_path.exists()
    res = extract_maritime_document(pdf_path.name, pdf_path.read_bytes())

    assert res["vessel"] == "EVERGREEN MARINE"
    assert "JEBEL ALI" in (res["pod"] or "").upper()
    assert res["mbl"] == "MBLCOPY87667888"
    assert res["hbl"] == "PLMAAJEA00081"
    assert res["eta"] == "2019-02-07"
    # LFD box was blank on the real PDF, but footnote stated 5 Free Days -> derived 2019-02-12
    assert res["free_time_deadline"] == "2019-02-12"
    assert res["deadline_source"] == "derived_eta_plus_5d"
    # Must NOT grab Invoice No CEXP190150 — must grab actual container ABCU9877666!
    containers = [r["container"] for r in res["records"]]
    assert containers == ["ABCU9877666"]
    assert res["records"][0]["equipment_type"] == "20DC"


def test_real_maersk_ocean_bol_multi_container_and_watermark():
    pdf_path = REAL_PDF_DIR / "maersk_bol.pdf"
    assert pdf_path.exists()
    res = extract_maritime_document(pdf_path.name, pdf_path.read_bytes())

    assert res["vessel"] == "SANTA INES"
    assert res["voyage"] == "516N"
    assert (res["pol"] or "").lower() == "santos"
    assert (res["pod"] or "").lower() == "taichung"
    assert res["mbl"] == "250600904"
    # Must NOT grab postal code CITY408028! Must extract BOTH real containers (including watermark-repaired TRHU3999270)
    containers = {r["container"] for r in res["records"]}
    assert "CITY408028" not in containers
    assert "MRSU0238850" in containers
    assert "TRHU3999270" in containers
    assert validate_iso6346("MRSU0238850")["valid"] is True
    assert validate_iso6346("TRHU3999270")["valid"] is True


def test_real_fresa_ocean_bol_pdf():
    pdf_path = REAL_PDF_DIR / "fresa_ocean_bol.pdf"
    assert pdf_path.exists()
    res = extract_maritime_document(pdf_path.name, pdf_path.read_bytes())

    assert res["mbl"] == "PLMAAJEA00081"
    assert "JEBEL ALI" in (res["pod"] or "").upper()
    assert [r["container"] for r in res["records"]] == ["ABCU9877666"]


def test_blank_port_noa_does_not_hallucinate_headers():
    pdf_path = REAL_PDF_DIR / "port_noa.pdf"
    assert pdf_path.exists()
    res = extract_maritime_document(pdf_path.name, pdf_path.read_bytes())

    # Old regex falsely extracted "IMO Number" as vessel_name; v2 must reject header stopwords
    assert res["vessel"] != "IMO Number"
    assert res["records"][0]["status"] == "exception"


def test_api_health_and_daily_15_lead_generation():
    with TestClient(app) as c:
        h = c.get("/api/health")
        assert h.status_code == 200
        body = h.json()
        assert body["status"] == "operational"
        assert body["linkedin_cookies_used"] is False

        gen = c.post("/api/leads/generate-daily", json={"regions": ["All"], "count": 15})
        assert gen.status_code == 200
        data = gen.json()
        assert data["generated_count"] == 15
        regions_hit = {l["region"] for l in data["leads"]}
        assert len(regions_hit) >= 5

        # Verify live searoute ocean corridors GeoJSON
        routes = c.get("/api/routes")
        assert routes.status_code == 200
        gj = routes.json()
        assert gj["type"] == "FeatureCollection"
        route_feats = [f for f in gj["features"] if f["properties"].get("kind") == "route"]
        assert len(route_feats) >= 3
        assert route_feats[0]["properties"]["distance_nm"] > 100

        # Verify formal ReportLab FMC/Carrier Dispute Dossier PDF export
        shipments = c.get("/api/shipments").json()["shipments"]
        pdf_resp = c.get(f"/api/shipments/{shipments[0]['id']}/dispute-pdf")
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers["content-type"] == "application/pdf"
        assert pdf_resp.content[:4] == b"%PDF"

        # Verify Excel (.xlsx) & CSV exports
        xlsx_resp = c.get("/api/shipments/export.xlsx")
        assert xlsx_resp.status_code == 200
        assert xlsx_resp.content[:2] == b"PK"  # ZIP/XLSX magic header
        csv_resp = c.get("/api/shipments/export.csv")
        assert csv_resp.status_code == 200
        assert "Container" in csv_resp.text

        # Verify 7-Day Batch Leakage Audit PDF from real PDFs
        audit_pdf = c.get("/api/audit/demo-pdf?client_name=Apex+Maritime")
        assert audit_pdf.status_code == 200
        assert audit_pdf.content[:4] == b"%PDF"

        # Verify multi-tenant workspace isolation
        isolated = c.get("/api/shipments", headers={"X-Workspace-Id": "isolated-client-test"})
        assert isolated.status_code == 200
        assert len(isolated.json()["shipments"]) == 0

        # Verify inbox sync endpoint responds cleanly when unconfigured
        inbox_resp = c.post("/api/inbox/sync")
        assert inbox_resp.status_code == 200
        assert inbox_resp.json()["status"] in {"not_configured", "synced"}

        # Verify regional tariff slabs + HITL inline edit + live tracking connector
        s0 = shipments[0]
        assert s0.get("tariff_info", {}).get("currency") in {"USD", "AED", "GBP", "EUR", "AUD"}
        patched = c.patch(
            f"/api/shipments/{s0['id']}",
            json={"deadline": "2026-12-20", "customs_status": "cleared", "freight_hold": "released"},
        )
        assert patched.status_code == 200
        assert patched.json()["shipment"]["deadline"] == "2026-12-20"
        track = c.post(f"/api/shipments/{s0['id']}/sync-tracking")
        assert track.status_code == 200
        assert "provider" in track.json()

        # Verify Gemini health metadata and reverify-all endpoint contract
        assert "gemini" in body
        assert "model" in body["gemini"]
        rev = c.post("/api/leads/reverify-all?limit=1", headers={"X-Workspace-Id": "isolated-client-test"})
        assert rev.status_code == 200
        assert rev.json()["audited"] == 0


def test_lead_qualification_guards_and_connect_note_limits():
    # Rejects enterprise giants, non-maritime industries, generic headlines, and broken names
    v_giant, _, _, _ = compute_lead_verdict(
        "Safnam Adani", "Operations", "DP World", "Gulf", True, True, True, True, []
    )
    assert v_giant == "REJECTED"

    v_non_maritime, _, _, _ = compute_lead_verdict(
        "Jane Doe", "Director", "Glow Cosmetics Ltd", "UK", False, False, False, False, []
    )
    assert v_non_maritime == "REJECTED"

    v_generic, _, _, _ = compute_lead_verdict(
        "Roberto Espinosa", "Manager", "International Freight", "US", False, False, False, False, []
    )
    assert v_generic == "REJECTED"

    assert _is_valid_person_name("Dennis de Jong") is True
    assert _is_valid_person_name("general manager at globezone freight") is False

    # Promotes verified mid-market maritime operator with MX to AUTO_SEND_READY
    v_auto, score_auto, _, ch_auto = compute_lead_verdict(
        "Ibrahim Bukhari", "Managing Director", "Seagull Freight Services Ltd", "UK",
        maritime_verified=True, mx_valid=True, has_website=True, has_whatsapp=False,
        buying_signals=["Site verified (ocean freight)"],
    )
    assert v_auto == "AUTO_SEND_READY"
    assert score_auto >= 80
    assert ch_auto == "EMAIL_AND_LINKEDIN"

    # Domain verification & email priority
    assert _domain_matches_company("https://velocityg.com/", "Velocity Global Logistics UK") is True
    assert _domain_matches_company("https://averitt.com/", "International Freight") is False
    assert _pick_best_email(["icon@sentry.io", "info@codirex.nl", "ops@codirex.nl"], "codirex.nl") == "ops@codirex.nl"

    # Free LinkedIn 200-char Connect Note cap holds even on long inputs
    long_note = compose_linkedin_connect_note(
        "Alessandro", "Super Ultra Continental Ocean Container Freight Forwarding Services International Ltd", "Port of Los Angeles / Long Beach (USLAX)"
    )
    assert len(long_note) <= 200
    assert isinstance(get_gemini_status()["enabled"], bool)


def test_invoice_overcharge_auditor_shipment_threading_and_hitl_queue():
    from backend.invoice_auditor import audit_demurrage_invoice

    audit = audit_demurrage_invoice(
        container="ABCU9877666",
        pod="Savannah (USSAV)",
        equipment_type="40HC",
        discharge_or_avail_date="2026-11-02",
        gate_out_or_return_date="2026-11-12",
        contracted_free_days=4,
        carrier_billed_usd=1960.0,
        exclude_weekends=True,
        carrier_hold_days=1,
        terminal_closed_days=1,
        carrier="CMA CGM",
        mbl="MBLCOPY87667888",
    )
    assert audit["verdict"] == "OVERCHARGE_DETECTED"
    assert audit["overcharge_usd"] > 0
    assert audit["weekend_days_excluded"] >= 2
    assert "FORMAL D&D INVOICE CREDIT REQUEST" in audit["dispute_subject"]

    hdr = {"X-Workspace-Id": "hitl-test-ws"}
    with TestClient(app) as c:
        # Shipment Threading: re-ingesting same PDF merges into existing container rather than duplicating
        r1 = c.post("/api/shipments/test-real-pdf/fresa_arrival_notice.pdf", headers=hdr)
        r2 = c.post("/api/shipments/test-real-pdf/fresa_arrival_notice.pdf", headers=hdr)
        assert r1.status_code == 200 and r2.status_code == 200
        assert r2.json()["saved_records"][0]["threaded_update"] is True
        ws_shipments = c.get("/api/shipments", headers=hdr).json()["shipments"]
        abcu_count = sum(1 for s in ws_shipments if s["container"] == "ABCU9877666")
        assert abcu_count == 1

        # Audit invoice triggers HITL CARRIER_CREDIT_DISPUTE and human can approve it
        inv = c.post(
            "/api/shipments/audit-invoice",
            headers=hdr,
            json={
                "container": "ABCU9877666",
                "pod": "Savannah (USSAV)",
                "equipment_type": "40HC",
                "discharge_or_avail_date": "2026-11-02",
                "gate_out_or_return_date": "2026-11-12",
                "contracted_free_days": 4,
                "carrier_billed_usd": 1960,
                "carrier_hold_days": 1,
                "terminal_closed_days": 1,
                "carrier": "CMA CGM",
                "mbl": "MBLCOPY87667888",
            },
        )
        assert inv.status_code == 200
        assert inv.json()["verdict"] == "OVERCHARGE_DETECTED"

        q = c.get("/api/hitl/actions", headers=hdr)
        assert q.status_code == 200
        pending = [a for a in q.json()["actions"] if a["action_type"] == "CARRIER_CREDIT_DISPUTE"]
        assert len(pending) == 1
        app_resp = c.post(f"/api/hitl/actions/{pending[0]['id']}/approve", headers=hdr)
        assert app_resp.status_code == 200
        assert app_resp.json()["action"]["status"] == "approved"


def test_batch_cash_recovery_auditor_and_per_lead_quotes():
    from backend.invoice_auditor import (
        SAMPLE_INVOICE_AUDIT_CSV,
        audit_batch_invoices,
        render_cash_recovery_audit_pdf,
        suggest_lead_pricing_quote,
    )

    q_us = suggest_lead_pricing_quote("US", "50-150 staff", "Ocean Forwarder", 92)
    assert q_us["tier_label"] == "Tier 1 US Mid-Market"
    assert q_us["currency"] == "USD"

    assert suggest_lead_pricing_quote("UK", "20-40 staff", "Forwarder", 84)["currency"] == "GBP"
    assert suggest_lead_pricing_quote("Europe", "20-40 staff", "Forwarder", 84)["currency"] == "EUR"
    assert suggest_lead_pricing_quote("Australia", "20-40 staff", "Forwarder", 84)["currency"] == "AUD"
    assert suggest_lead_pricing_quote("Gulf", "20-40 staff", "Forwarder", 84)["currency"] == "AED"

    q_in = suggest_lead_pricing_quote("India", "20-50 staff", "CHA", 80)
    assert q_in["currency"] == "INR"

    batch = audit_batch_invoices("sample.csv", SAMPLE_INVOICE_AUDIT_CSV.encode("utf-8"), client_name="Apex Maritime")
    assert batch["invoices_audited"] == 5
    assert batch["overcharged_count"] >= 3
    assert batch["total_overcharge_usd"] > 0

    pdf_bytes = render_cash_recovery_audit_pdf(batch)
    assert pdf_bytes[:4] == b"%PDF"

    with TestClient(app) as c:
        csv_resp = c.get("/api/audit/sample-invoices.csv")
        assert csv_resp.status_code == 200
        assert "ABCU9877666" in csv_resp.text

        res_json = c.post(
            "/api/audit/invoices-batch",
            files={"file": ("sample.csv", SAMPLE_INVOICE_AUDIT_CSV.encode("utf-8"), "text/csv")},
            data={"client_name": "Apex Maritime"},
        )
        assert res_json.status_code == 200
        assert res_json.json()["invoices_audited"] == 5

        res_pdf = c.post(
            "/api/audit/invoices-batch-pdf",
            files={"file": ("sample.csv", SAMPLE_INVOICE_AUDIT_CSV.encode("utf-8"), "text/csv")},
            data={"client_name": "Apex Maritime"},
        )
        assert res_pdf.status_code == 200
        assert res_pdf.content[:4] == b"%PDF"

        leads_resp = c.get("/api/leads")
        assert leads_resp.status_code == 200
        leads = leads_resp.json()["leads"]
        if leads:
            assert "suggested_quote" in leads[0]
            assert "recommended_mrr" in leads[0]["suggested_quote"]
