"""
pyTan Maritime — Batch ZIP Historical Demurrage & Detention Leakage Audit Engine
Processes a .zip archive of carrier PDFs/EMLs/TXTs (or real sample folder) and
generates both structured audit JSON and an executive ReportLab PDF report.
"""
from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.extractor import extract_maritime_document

CHARCOAL = colors.HexColor("#181A1F")
BRASS = colors.HexColor("#B87E36")
SLATE = colors.HexColor("#4B515C")
LIGHT_BG = colors.HexColor("#F5F3EE")
BORDER = colors.HexColor("#D6D1C7")
ALERT = colors.HexColor("#B84A39")


def run_batch_audit_from_zip(zip_bytes: bytes, client_name: str = "Prospective Operator") -> dict[str, Any]:
    docs_summary: list[dict[str, Any]] = []
    all_records: list[dict[str, Any]] = []

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            fname = Path(info.filename).name
            if not fname or fname.startswith(".") or fname.startswith("__"):
                continue
            ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
            if ext not in {"pdf", "eml", "txt", "csv"}:
                continue
            raw = zf.read(info)
            res = extract_maritime_document(fname, raw)
            docs_summary.append({
                "filename": fname,
                "pages": res["page_count"],
                "containers": res["containers_detected"],
                "vessel": res["vessel"] or "Unresolved",
                "pod": res["pod"] or "Unresolved",
                "deadline": res["free_time_deadline"] or "MISSING",
                "deadline_source": res["deadline_source"],
            })
            all_records.extend(res["records"])

    return _summarize_audit(client_name, docs_summary, all_records)


def run_batch_audit_from_dir(folder: Path, client_name: str = "Demo Carrier Batch") -> dict[str, Any]:
    docs_summary: list[dict[str, Any]] = []
    all_records: list[dict[str, Any]] = []
    for path in sorted(folder.glob("*.pdf")):
        res = extract_maritime_document(path.name, path.read_bytes())
        docs_summary.append({
            "filename": path.name,
            "pages": res["page_count"],
            "containers": res["containers_detected"],
            "vessel": res["vessel"] or "Unresolved",
            "pod": res["pod"] or "Unresolved",
            "deadline": res["free_time_deadline"] or "MISSING",
            "deadline_source": res["deadline_source"],
        })
        all_records.extend(res["records"])
    return _summarize_audit(client_name, docs_summary, all_records)


def _summarize_audit(
    client_name: str,
    docs_summary: list[dict[str, Any]],
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    total_containers = len(records)
    exceptions = [r for r in records if r["status"] == "exception"]
    missing_lfd = sum(1 for r in records if not r.get("deadline"))
    iso_issues = sum(
        1 for r in records if any("ISO 6346" in f or "Watermark" in f or "container" in f.lower() for f in r.get("failures", []))
    )
    # Estimate 4-day demurrage exposure per exception container + accrued
    direct_exposure_usd = sum((r.get("daily_tariff_usd", 245) * 4) + r.get("accrued_exposure_usd", 0) for r in exceptions)
    # Annualized projection assuming batch represents ~1 week of traffic (x12 conservative scaling)
    projected_annual_leakage_usd = max(direct_exposure_usd * 12, total_containers * 320)
    recoverable_dispute_usd = round(direct_exposure_usd * 0.65)
    projected_savings_usd = round(projected_annual_leakage_usd * 0.72)

    return {
        "client_name": client_name,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "documents_audited": len(docs_summary),
        "containers_detected": total_containers,
        "exceptions_flagged": len(exceptions),
        "missing_lfd_count": missing_lfd,
        "iso_or_watermark_issues": iso_issues,
        "direct_exposure_usd": direct_exposure_usd,
        "recoverable_dispute_usd": recoverable_dispute_usd,
        "projected_annual_leakage_usd": projected_annual_leakage_usd,
        "projected_annual_savings_usd": projected_savings_usd,
        "documents": docs_summary,
        "records": records,
    }


def render_batch_audit_pdf(audit: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=f"Demurrage Leakage Audit - {audit['client_name']}",
    )
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=16, textColor=CHARCOAL, spaceAfter=4)
    sub = ParagraphStyle("Sub", parent=styles["Normal"], fontName="Helvetica", fontSize=9.5, textColor=SLATE, spaceAfter=14)
    sec = ParagraphStyle("Sec", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, textColor=BRASS, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=13, textColor=CHARCOAL)

    story: list[Any] = [
        Paragraph(f"7-DAY DEMURRAGE &amp; DETENTION LEAKAGE AUDIT", h1),
        Paragraph(f"Prepared for: <b>{audit['client_name']}</b>  |  Generated: {audit['generated_at']}  |  pyTan Maritime Intelligence", sub),
    ]

    kpi_rows = [
        ["Documents Audited", str(audit["documents_audited"]), "Containers Extracted", str(audit["containers_detected"])],
        ["Exceptions Flagged", str(audit["exceptions_flagged"]), "Missing LFD Deadlines", str(audit["missing_lfd_count"])],
        ["ISO / Watermark Anomalies", str(audit["iso_or_watermark_issues"]), "Immediate Batch Risk", f"${audit['direct_exposure_usd']:,}"],
        ["Disputable / Recoverable Est.", f"${audit['recoverable_dispute_usd']:,}", "Est. 12-Mo Savings (72%)", f"${audit['projected_annual_savings_usd']:,}"],
    ]
    kpi_tbl = Table(kpi_rows, colWidths=[1.75 * inch, 1.8 * inch, 1.85 * inch, 1.8 * inch])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(kpi_tbl)

    story.append(Paragraph("1. DOCUMENT-BY-DOCUMENT EXTRACTION AUDIT", sec))
    doc_rows = [["File", "Pages", "Boxes", "Vessel", "POD", "LFD (Source)"]]
    for d in audit["documents"][:25]:
        doc_rows.append([
            d["filename"][:26],
            str(d["pages"]),
            str(d["containers"]),
            (d["vessel"] or "—")[:18],
            (d["pod"] or "—")[:18],
            f"{d['deadline']} ({d['deadline_source'][:12]})",
        ])
    dtbl = Table(doc_rows, colWidths=[1.65 * inch, 0.5 * inch, 0.5 * inch, 1.35 * inch, 1.35 * inch, 1.85 * inch])
    dtbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), CHARCOAL),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(dtbl)

    story.append(Paragraph("2. RECOMMENDED DEPLOYMENT &amp; RECOVERY ACTION PLAN", sec))
    story.append(Paragraph(
        f"Based on {audit['documents_audited']} carrier documents audited for {audit['client_name']}, automating Arrival Notice PDF "
        f"extraction, dual-clock Demurrage/Detention alerting via WhatsApp, and 1-click carrier dispute dossiers is projected to recover "
        f"or prevent approximately <b>${audit['projected_annual_savings_usd']:,}/year</b>. "
        f"100% of this diagnostic audit fee is credited toward production setup if deployed within 14 days.",
        body,
    ))
    story.append(Spacer(1, 10))

    doc.build(story)
    return buf.getvalue()
