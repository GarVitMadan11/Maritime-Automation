"""
Verification suite testing pyTan Maritime v2 extractor against REAL online maritime PDFs
and verifying FastAPI endpoints + Cookie-Free Daily Lead Generator.
"""
from pathlib import Path
from fastapi.testclient import TestClient

from backend.extractor import extract_maritime_document, validate_iso6346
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
