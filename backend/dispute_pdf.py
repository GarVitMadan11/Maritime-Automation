"""
pyTan Maritime Legal Dispute Dossier PDF Generator — powered by ReportLab (BSD)
Generates a formal, print-ready FMC OSRA 2022 / Carrier Demurrage & Detention
Dispute & Waiver Packet PDF ready to attach to carrier dispute portals.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.extractor import build_dispute_packet

CHARCOAL = colors.HexColor("#181A1F")
BRASS = colors.HexColor("#B87E36")
SLATE = colors.HexColor("#4B515C")
LIGHT_BG = colors.HexColor("#F5F3EE")
BORDER = colors.HexColor("#D6D1C7")


def render_dispute_dossier_pdf(shipment: dict[str, Any]) -> bytes:
    packet = build_dispute_packet(shipment)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f"Demurrage Dispute Dossier - {shipment['container']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=16, textColor=CHARCOAL, spaceAfter=4)
    sub_style = ParagraphStyle("SubCustom", parent=styles["Normal"], fontName="Helvetica", fontSize=9.5, textColor=SLATE, spaceAfter=14)
    sec_style = ParagraphStyle("SecCustom", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, textColor=BRASS, spaceBefore=12, spaceAfter=6)
    body_style = ParagraphStyle("BodyCustom", parent=styles["Normal"], fontName="Helvetica", fontSize=9.5, leading=14, textColor=CHARCOAL)

    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    story: list[Any] = []

    story.append(Paragraph("FORMAL DEMURRAGE &amp; DETENTION DISPUTE DOSSIER", title_style))
    story.append(Paragraph(f"Prepared via pyTan Maritime Compliance Desk  |  Generated: {generated_utc}  |  Ref: {shipment['id']}", sub_style))

    # Shipment & Container Metadata Table
    meta_rows = [
        ["Container Number", shipment["container"], "Equipment Type", shipment.get("equipment_type", "40HC")],
        ["Ocean Carrier", shipment["carrier"], "Vessel / Voyage", f"{shipment['vessel']} / {shipment.get('voyage') or 'N/A'}"],
        ["Master B/L (MBL)", shipment.get("mbl") or "N/A", "House B/L (HBL)", shipment.get("hbl") or "N/A"],
        ["Port of Loading", shipment.get("pol") or "N/A", "Port of Discharge", shipment["pod"]],
        ["Documented LFD", shipment.get("deadline") or "MISSING ON NOTICE", "LFD Source", shipment.get("deadline_source", "carrier notice")],
        ["Daily Tariff Rate", f"${shipment.get('daily_tariff_usd', 245)}/day", "Accrued Exposure", f"${shipment.get('accrued_exposure_usd', 0):,}"],
    ]
    tbl = Table(meta_rows, colWidths=[1.45 * inch, 2.05 * inch, 1.45 * inch, 2.15 * inch])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
        ("BACKGROUND", (2, 0), (2, -1), LIGHT_BG),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTNAME", (3, 0), (3, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("TEXTCOLOR", (0, 0), (-1, -1), CHARCOAL),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(tbl)

    story.append(Paragraph("1. REGULATORY &amp; CONTRACTUAL BASIS", sec_style))
    story.append(Paragraph(packet["regulatory_basis"], body_style))

    story.append(Paragraph("2. COMPLIANCE AUDIT &amp; EVIDENCE FINDINGS", sec_style))
    failures = shipment.get("failures") or ["Delayed container availability / terminal appointment restriction prior to Last Free Day."]
    for idx, f in enumerate(failures, 1):
        story.append(Paragraph(f"{idx}. {f}", body_style))
        story.append(Spacer(1, 3))

    story.append(Paragraph("3. FORMAL NOTICE TO CARRIER DISPUTES DESK", sec_style))
    for para in packet["body"].split("\n\n"):
        story.append(Paragraph(para.replace("\n", "<br/>"), body_style))
        story.append(Spacer(1, 6))

    story.append(Spacer(1, 14))
    sig_table = Table(
        [
            ["Authorized Operations Officer:", "____________________________________", "Date:", "________________"],
            ["Company / Forwarder Stamp:", "____________________________________", "Dispute Status:", "PENDING CARRIER CREDIT"],
        ],
        colWidths=[1.8 * inch, 2.5 * inch, 1.0 * inch, 1.8 * inch],
    )
    sig_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (-1, -1), SLATE),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(sig_table)

    doc.build(story)
    return buf.getvalue()
