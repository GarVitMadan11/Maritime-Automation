"""
pyTan Maritime — Demurrage & Detention Carrier Invoice Overcharge Auditor
Audits carrier D&D invoices (single or batch CSV/Excel) against contracted free days,
excluded weekends, regional port public holidays, terminal-closed days, and
carrier/customs hold waivers (FMC OSRA 2022 / 46 CFR Part 541).
Also computes region & company-size-aware commercial quotes per lead.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from backend.tariffs import calculate_regional_tariff

# Fixed-date / major port terminal holiday (MM-DD) lookup by regional tariff label
PORT_HOLIDAYS_MMDD: dict[str, set[str]] = {
    "United States": {"01-01", "01-20", "05-26", "07-04", "09-01", "11-11", "11-27", "12-25"},
    "United Kingdom": {"01-01", "04-18", "04-21", "05-05", "05-26", "08-25", "12-25", "12-26"},
    "Western Europe": {"01-01", "04-21", "05-01", "05-29", "12-25", "12-26"},
    "Australia": {"01-01", "01-26", "04-25", "12-25", "12-26"},
    "UAE / Gulf": {"01-01", "12-02", "12-03"},
    "India": {"01-26", "05-01", "08-15", "10-02", "12-25"},
    "South America": {"01-01", "05-01", "09-07", "11-02", "12-25"},
}

SAMPLE_INVOICE_AUDIT_CSV = """container,pod,carrier,equipment_type,mbl,discharge_date,gate_out_date,free_days,billed_usd,billed_days,carrier_hold_days,terminal_closed_days
ABCU9877666,Savannah (USSAV),CMA CGM,40HC,MBLCOPY87667888,2026-11-02,2026-11-12,4,1960,7,1,1
MSCU1234566,New York / NJ (USNYC),MSC,40HC,MEDUNY884120,2026-11-10,2026-11-20,4,1650,6,1,0
TRHU3999270,Felixstowe (GBFXT),EVERGREEN,20DC,EGLV14900821,2026-11-04,2026-11-14,5,680,6,0,1
ONEU9042117,Nhava Sheva / JNPT (INNSA),ONE,40HC,ONEYINNSA4901,2026-11-01,2026-11-11,5,595,6,1,0
CMAU4821902,Jebel Ali (AEJEA),CMA CGM,40HC,MBLCOPY87667890,2026-11-05,2026-11-13,5,420,4,0,0
"""


def _register_times_new_roman() -> tuple[str, str, str]:
    """Registers Windows Times New Roman TTF if available, else standard PDF Times-Roman."""
    reg_path = Path(r"C:\Windows\Fonts\times.ttf")
    bd_path = Path(r"C:\Windows\Fonts\timesbd.ttf")
    it_path = Path(r"C:\Windows\Fonts\timesi.ttf")
    bi_path = Path(r"C:\Windows\Fonts\timesbi.ttf")
    if reg_path.exists() and bd_path.exists():
        if "TimesNewRoman" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("TimesNewRoman", str(reg_path)))
            pdfmetrics.registerFont(TTFont("TimesNewRoman-Bold", str(bd_path)))
            if it_path.exists():
                pdfmetrics.registerFont(TTFont("TimesNewRoman-Italic", str(it_path)))
            if bi_path.exists():
                pdfmetrics.registerFont(TTFont("TimesNewRoman-BoldItalic", str(bi_path)))
            registerFontFamily(
                "TimesNewRoman",
                normal="TimesNewRoman",
                bold="TimesNewRoman-Bold",
                italic="TimesNewRoman-Italic" if it_path.exists() else "TimesNewRoman",
                boldItalic="TimesNewRoman-BoldItalic" if bi_path.exists() else "TimesNewRoman-Bold",
            )
        return "TimesNewRoman", "TimesNewRoman-Bold", "TimesNewRoman-Italic" if it_path.exists() else "TimesNewRoman"
    return "Times-Roman", "Times-Bold", "Times-Italic"


def _parse_iso_date(val: str | None) -> date | None:
    if not val:
        return None
    s = str(val).strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _count_weekend_and_holiday_days(start_d: date, end_d: date, region_label: str) -> tuple[int, int]:
    if end_d < start_d:
        return 0, 0
    holidays = PORT_HOLIDAYS_MMDD.get(region_label, set())
    weekends = 0
    holiday_non_weekend = 0
    cur = start_d
    while cur <= end_d:
        if cur.weekday() >= 5:
            weekends += 1
        elif cur.strftime("%m-%d") in holidays:
            holiday_non_weekend += 1
        cur += timedelta(days=1)
    return weekends, holiday_non_weekend


def audit_demurrage_invoice(
    container: str,
    pod: str,
    equipment_type: str,
    discharge_or_avail_date: str,
    gate_out_or_return_date: str,
    contracted_free_days: int,
    carrier_billed_usd: float,
    carrier_billed_days: int | None = None,
    exclude_weekends: bool = True,
    exclude_holidays: bool = True,
    carrier_hold_days: int = 0,
    terminal_closed_days: int = 0,
    carrier: str = "CARRIER",
    mbl: str = "",
) -> dict[str, Any]:
    """
    Audits a carrier D&D bill and computes exact rightful days, overcharged days,
    credit recovery USD, and ready-to-send HITL dispute language.
    """
    start_d = _parse_iso_date(discharge_or_avail_date)
    end_d = _parse_iso_date(gate_out_or_return_date)
    if not start_d or not end_d:
        raise ValueError("Both availability/discharge date and gate-out/return date are required (YYYY-MM-DD).")
    if end_d < start_d:
        raise ValueError("Gate-out / return date cannot be earlier than discharge / availability date.")

    base_tariff = calculate_regional_tariff(pod, equipment_type, days_overdue=0)
    region_label = base_tariff["region_label"]

    total_calendar_days = (end_d - start_d).days + 1
    wk_raw, hol_raw = _count_weekend_and_holiday_days(start_d, end_d, region_label)
    weekend_days_in_span = wk_raw if exclude_weekends else 0
    holiday_days_in_span = hol_raw if exclude_holidays else 0

    non_billable_days = (
        max(0, int(contracted_free_days))
        + weekend_days_in_span
        + holiday_days_in_span
        + max(0, int(carrier_hold_days))
        + max(0, int(terminal_closed_days))
    )
    rightful_billable_days = max(0, total_calendar_days - non_billable_days)

    tariff = calculate_regional_tariff(pod, equipment_type, days_overdue=rightful_billable_days)
    rightful_usd = float(tariff["accrued_usd"])
    billed_usd = round(float(carrier_billed_usd), 2)
    overcharge_usd = round(max(0.0, billed_usd - rightful_usd), 2)

    if carrier_billed_days is not None and carrier_billed_days > 0:
        billed_days_resolved = int(carrier_billed_days)
    else:
        rate = max(1, int(tariff["daily_rate_usd"]))
        billed_days_resolved = max(rightful_billable_days, round(billed_usd / rate)) if overcharge_usd > 0 else rightful_billable_days

    overcharged_days = max(0, billed_days_resolved - rightful_billable_days)
    verdict = "OVERCHARGE_DETECTED" if overcharge_usd >= 25.0 else "VERIFIED_ACCURATE"

    dispute_grounds: list[str] = []
    if exclude_weekends and weekend_days_in_span > 0:
        dispute_grounds.append(
            f"{weekend_days_in_span} weekend day(s) improperly counted against free time / billable clock."
        )
    if exclude_holidays and holiday_days_in_span > 0:
        dispute_grounds.append(
            f"{holiday_days_in_span} port public holiday(s) in {region_label} excluded from billable days."
        )
    if carrier_hold_days > 0:
        dispute_grounds.append(
            f"{carrier_hold_days} day(s) of carrier/DO hold — non-assessable under OSRA 2022 incentive principle."
        )
    if terminal_closed_days > 0:
        dispute_grounds.append(
            f"{terminal_closed_days} day(s) of unavailable terminal gate appointments / closed windows."
        )
    if overcharge_usd > 0 and not dispute_grounds:
        dispute_grounds.append(
            f"Tiered daily slab mismatch: billed ${billed_usd:,.2f} vs rightful tariff ${rightful_usd:,.2f}."
        )

    is_us = region_label == "United States"
    reg_ref = (
        "46 CFR Part 541 (FMC OSRA 2022 Incentive Principle & Billing Rule)"
        if is_us
        else f"{region_label} Port Tariff & Carrier Waiver Standard"
    )
    dispute_subject = (
        f"FORMAL D&D INVOICE CREDIT REQUEST (${overcharge_usd:,.2f} Overcharge) — "
        f"{container.upper()} | MBL {mbl or 'N/A'}"
    )
    grounds_bullets = "\n".join(f"- {g}" for g in dispute_grounds) or "- Tariff math verified accurate."
    dispute_body = (
        f"To: {carrier.upper()} Demurrage & Billing Disputes Desk\n"
        f"Container: {container.upper()} ({equipment_type}) | POD: {pod} | MBL: {mbl or 'N/A'}\n\n"
        f"Audit Summary ({start_d.isoformat()} → {end_d.isoformat()}, {total_calendar_days} calendar days):\n"
        f"- Carrier Billed: ${billed_usd:,.2f} ({billed_days_resolved} billed days)\n"
        f"- Rightful Charge: ${rightful_usd:,.2f} ({rightful_billable_days} billable days after "
        f"{contracted_free_days} free + {weekend_days_in_span} weekend + {holiday_days_in_span} holiday + "
        f"{carrier_hold_days} hold + {terminal_closed_days} gate-closed days)\n"
        f"- Net Credit / Waiver Requested: ${overcharge_usd:,.2f}\n\n"
        f"Regulatory & Factual Basis ({reg_ref}):\n"
        f"{grounds_bullets}\n\n"
        f"Please issue a revised credit note / invoice adjustment for ${overcharge_usd:,.2f} and confirm release."
    )

    return {
        "verdict": verdict,
        "container": container.upper(),
        "carrier": carrier.upper(),
        "pod": pod,
        "mbl": mbl,
        "region_label": region_label,
        "total_calendar_days": total_calendar_days,
        "weekend_days_excluded": weekend_days_in_span,
        "holiday_days_excluded": holiday_days_in_span,
        "contracted_free_days": int(contracted_free_days),
        "carrier_hold_days": int(carrier_hold_days),
        "terminal_closed_days": int(terminal_closed_days),
        "rightful_billable_days": rightful_billable_days,
        "carrier_billed_days": billed_days_resolved,
        "overcharged_days": overcharged_days,
        "rightful_usd": rightful_usd,
        "carrier_billed_usd": billed_usd,
        "overcharge_usd": overcharge_usd,
        "daily_rate_usd": tariff["daily_rate_usd"],
        "dispute_grounds": dispute_grounds,
        "dispute_subject": dispute_subject,
        "dispute_body": dispute_body,
    }


def _parse_rows_from_spreadsheet(filename: str, raw_bytes: bytes) -> list[dict[str, str]]:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "csv"
    if ext == "xlsx":
        wb = load_workbook(io.BytesIO(raw_bytes), data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return []
        headers = [str(h or "").strip().lower().replace(" ", "_") for h in all_rows[0]]
        parsed: list[dict[str, str]] = []
        for vals in all_rows[1:]:
            if not any(vals):
                continue
            parsed.append({headers[i]: ("" if vals[i] is None else str(vals[i]).strip()) for i in range(min(len(headers), len(vals)))})
        return parsed

    text = raw_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    return [
        {(k or "").strip().lower().replace(" ", "_"): (v or "").strip() for k, v in row.items()}
        for row in reader
        if any((v or "").strip() for v in row.values())
    ]


def audit_batch_invoices(filename: str, raw_bytes: bytes, client_name: str = "Prospective Maritime Client") -> dict[str, Any]:
    """
    Batch-audits an entire CSV or Excel (.xlsx) of closed container D&D bills
    and aggregates exact overcharges and dispute readiness.
    """
    rows = _parse_rows_from_spreadsheet(filename, raw_bytes)
    if not rows:
        raise ValueError("Uploaded spreadsheet is empty or missing headers.")

    results: list[dict[str, Any]] = []
    errors: list[str] = []

    for idx, row in enumerate(rows, start=2):
        container = row.get("container") or row.get("container_id") or row.get("box") or ""
        pod = row.get("pod") or row.get("port") or "Savannah (USSAV)"
        carrier = row.get("carrier") or "CARRIER"
        eq = row.get("equipment_type") or row.get("size") or "40HC"
        mbl = row.get("mbl") or row.get("bl") or ""
        discharge = row.get("discharge_date") or row.get("eta") or row.get("available_date") or ""
        gate_out = row.get("gate_out_date") or row.get("return_date") or row.get("empty_return") or ""
        free_days = int(float(row.get("free_days") or 4))
        billed_usd = float(re.sub(r"[^0-9.]", "", row.get("billed_usd") or row.get("billed_amount") or "0") or 0)
        billed_days_raw = row.get("billed_days") or ""
        billed_days = int(float(billed_days_raw)) if billed_days_raw else None
        hold_days = int(float(row.get("carrier_hold_days") or row.get("hold_days") or 0))
        closed_days = int(float(row.get("terminal_closed_days") or row.get("closed_days") or 0))

        if not container or not discharge or not gate_out:
            errors.append(f"Row {idx}: missing container, discharge_date, or gate_out_date")
            continue

        try:
            res = audit_demurrage_invoice(
                container=container,
                pod=pod,
                equipment_type=eq,
                discharge_or_avail_date=discharge,
                gate_out_or_return_date=gate_out,
                contracted_free_days=free_days,
                carrier_billed_usd=billed_usd,
                carrier_billed_days=billed_days,
                exclude_weekends=True,
                exclude_holidays=True,
                carrier_hold_days=hold_days,
                terminal_closed_days=closed_days,
                carrier=carrier,
                mbl=mbl,
            )
            results.append(res)
        except ValueError as exc:
            errors.append(f"Row {idx} ({container}): {exc}")

    overcharged_items = [r for r in results if r["verdict"] == "OVERCHARGE_DETECTED"]
    total_billed = round(sum(r["carrier_billed_usd"] for r in results), 2)
    total_rightful = round(sum(r["rightful_usd"] for r in results), 2)
    total_overcharge = round(sum(r["overcharge_usd"] for r in results), 2)

    return {
        "client_name": client_name,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "invoices_audited": len(results),
        "overcharged_count": len(overcharged_items),
        "total_billed_usd": total_billed,
        "total_rightful_usd": total_rightful,
        "total_overcharge_usd": total_overcharge,
        "overcharge_pct": round((total_overcharge / total_billed) * 100, 1) if total_billed > 0 else 0.0,
        "row_errors": errors,
        "results": results,
    }


def render_cash_recovery_audit_pdf(audit: dict[str, Any]) -> bytes:
    """Renders a client-ready Times New Roman Batch D&D Cash-Recovery Audit PDF."""
    font_reg, font_bold, font_ital = _register_times_new_roman()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"Carrier D&D Overcharge Recovery Audit - {audit['client_name']}",
        author="Garvit",
    )

    DARK = colors.HexColor("#14171D")
    BRASS = colors.HexColor("#B87B2E")
    BRASS_SOFT = colors.HexColor("#FAF3E8")
    SLATE = colors.HexColor("#374151")
    BORDER = colors.HexColor("#D6D1C7")
    ALERT = colors.HexColor("#B84A39")

    styles = getSampleStyleSheet()
    s_eyebrow = ParagraphStyle("Eyebrow", parent=styles["Normal"], fontName=font_bold, fontSize=8.5, textColor=BRASS, spaceAfter=4)
    s_h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontName=font_bold, fontSize=18, textColor=DARK, leading=22, spaceAfter=4)
    s_sub = ParagraphStyle("Sub", parent=styles["Normal"], fontName=font_ital, fontSize=9.5, textColor=SLATE, spaceAfter=12)
    s_sec = ParagraphStyle("Sec", parent=styles["Heading2"], fontName=font_bold, fontSize=11.5, textColor=BRASS, spaceBefore=12, spaceAfter=6)
    s_body = ParagraphStyle("Body", parent=styles["Normal"], fontName=font_reg, fontSize=9.5, leading=13.5, textColor=DARK)

    story: list[Any] = [
        Paragraph("CARRIER DEMURRAGE &amp; DETENTION CASH-RECOVERY AUDIT", s_eyebrow),
        Paragraph(f"Overcharge &amp; Credit Diagnostic for {audit['client_name']}", s_h1),
        Paragraph(f"Generated: {audit['generated_at']}  |  Prepared by Garvit (linkedin.com/in/garvit-madan)", s_sub),
    ]

    kpi_rows = [
        ["Invoices Audited", str(audit["invoices_audited"]), "Overcharged Bills Flagged", str(audit["overcharged_count"])],
        ["Total Carrier Billed", f"${audit['total_billed_usd']:,.2f}", "Rightful Tariff Total", f"${audit['total_rightful_usd']:,.2f}"],
        ["Recoverable Overcharge", f"${audit['total_overcharge_usd']:,.2f}", "Overbilling Share", f"{audit['overcharge_pct']}%"],
    ]
    kpi_tbl = Table(kpi_rows, colWidths=[1.75 * inch, 1.85 * inch, 1.85 * inch, 1.85 * inch])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), BRASS_SOFT),
        ("BACKGROUND", (2, 0), (2, -1), BRASS_SOFT),
        ("FONTNAME", (0, 0), (-1, -1), font_reg),
        ("FONTNAME", (0, 0), (0, -1), font_bold),
        ("FONTNAME", (2, 0), (2, -1), font_bold),
        ("TEXTCOLOR", (1, 2), (1, 2), ALERT),
        ("FONTNAME", (1, 2), (1, 2), font_bold),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(kpi_tbl)

    story.append(Paragraph("1. CONTAINER-BY-CONTAINER BILLING AUDIT", s_sec))
    rows = [["Container", "Carrier / POD", "Billed", "Rightful", "Overcharge", "Excluded Days"]]
    for item in audit["results"][:35]:
        excl = (
            f"{item['contracted_free_days']}F + {item['weekend_days_excluded']}W + "
            f"{item['holiday_days_excluded']}H + {item['carrier_hold_days'] + item['terminal_closed_days']}Hold"
        )
        rows.append([
            item["container"],
            f"{item['carrier']} · {item['pod'][:18]}",
            f"${item['carrier_billed_usd']:,.0f}",
            f"${item['rightful_usd']:,.0f}",
            f"${item['overcharge_usd']:,.0f}",
            excl,
        ])
    dtbl = Table(rows, colWidths=[1.15 * inch, 1.95 * inch, 0.78 * inch, 0.78 * inch, 0.88 * inch, 1.76 * inch])
    dtbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), DARK),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTNAME", (0, 1), (-1, -1), font_reg),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(dtbl)

    story.append(Paragraph("2. NEXT STEPS TO RECOVER &amp; PREVENT FUTURE LEAKAGE", s_sec))
    story.append(Paragraph(
        f"Across {audit['invoices_audited']} audited container invoices for {audit['client_name']}, "
        f"<b>${audit['total_overcharge_usd']:,.2f}</b> was billed over excluded weekends, port holidays, carrier DO holds, or closed gate days. "
        f"Formal OSRA 2022 / Tariff Credit Requests are ready for 1-click dispatch from the Operations Desk.<br/><br/>"
        f"<b>Contact Garvit:</b> LinkedIn: linkedin.com/in/garvit-madan  |  Email: madangarvit5@gmail.com",
        s_body,
    ))
    doc.build(story)
    return buf.getvalue()


REGION_QUOTE_BANDS: dict[str, dict[str, dict[str, str]]] = {
    "US": {
        "mid_plus": {
            "tier_label": "Tier 1 US Mid-Market",
            "currency": "USD",
            "audit_fee": "$750 (100% credited to setup; Free 5-bill pilot for Pioneer #1-3)",
            "setup_fee": "$3,000 - $4,500",
            "mrr_range": "$1,500 - $2,500/mo",
            "recommended_mrr": "$1,750/mo",
            "quote_summary": "Audit: $750 (or Free 5-bill pilot) | Setup: $3,500 | MRR: $1,750/mo + optional 15% dispute recovery",
        },
        "std": {
            "tier_label": "Tier 1 US Independent",
            "currency": "USD",
            "audit_fee": "$490 (100% credited to setup; Free 5-notice diagnostic for Pioneer #1-3)",
            "setup_fee": "$1,500 - $2,000",
            "mrr_range": "$750 - $1,150/mo",
            "recommended_mrr": "$950/mo",
            "quote_summary": "Audit: $490 (or Free 5-notice pilot) | Setup: $1,500 | MRR: $950/mo",
        },
    },
    "UK": {
        "mid_plus": {
            "tier_label": "Tier 1 UK Mid-Market",
            "currency": "GBP",
            "audit_fee": "£590 (100% credited to setup; Free 5-bill pilot for Pioneer #1-3)",
            "setup_fee": "£2,400 - £3,500",
            "mrr_range": "£1,200 - £1,950/mo",
            "recommended_mrr": "£1,400/mo",
            "quote_summary": "Audit: £590 (or Free 5-bill pilot) | Setup: £2,750 | MRR: £1,400/mo + optional 15% dispute recovery",
        },
        "std": {
            "tier_label": "Tier 1 UK Independent",
            "currency": "GBP",
            "audit_fee": "£390 (100% credited to setup; Free 5-notice diagnostic for Pioneer #1-3)",
            "setup_fee": "£1,200 - £1,600",
            "mrr_range": "£600 - £900/mo",
            "recommended_mrr": "£750/mo",
            "quote_summary": "Audit: £390 (or Free 5-notice pilot) | Setup: £1,250 | MRR: £750/mo",
        },
    },
    "Europe": {
        "mid_plus": {
            "tier_label": "Tier 1 Europe Mid-Market",
            "currency": "EUR",
            "audit_fee": "€690 (100% credited to setup; Free 5-bill pilot for Pioneer #1-3)",
            "setup_fee": "€2,800 - €4,200",
            "mrr_range": "€1,400 - €2,300/mo",
            "recommended_mrr": "€1,650/mo",
            "quote_summary": "Audit: €690 (or Free 5-bill pilot) | Setup: €3,200 | MRR: €1,650/mo + optional 15% dispute recovery",
        },
        "std": {
            "tier_label": "Tier 1 Europe Independent",
            "currency": "EUR",
            "audit_fee": "€450 (100% credited to setup; Free 5-notice diagnostic for Pioneer #1-3)",
            "setup_fee": "€1,400 - €1,850",
            "mrr_range": "€700 - €1,050/mo",
            "recommended_mrr": "€890/mo",
            "quote_summary": "Audit: €450 (or Free 5-notice pilot) | Setup: €1,400 | MRR: €890/mo",
        },
    },
    "Australia": {
        "mid_plus": {
            "tier_label": "Tier 1 Australia Mid-Market",
            "currency": "AUD",
            "audit_fee": "A$1,150 (100% credited to setup; Free 5-bill pilot for Pioneer #1-3)",
            "setup_fee": "A$4,600 - A$6,800",
            "mrr_range": "A$2,300 - A$3,800/mo",
            "recommended_mrr": "A$2,700/mo",
            "quote_summary": "Audit: A$1,150 (or Free 5-bill pilot) | Setup: A$5,200 | MRR: A$2,700/mo",
        },
        "std": {
            "tier_label": "Tier 1 Australia Independent",
            "currency": "AUD",
            "audit_fee": "A$750 (100% credited to setup; Free 5-notice diagnostic for Pioneer #1-3)",
            "setup_fee": "A$2,300 - A$3,000",
            "mrr_range": "A$1,150 - A$1,750/mo",
            "recommended_mrr": "A$1,450/mo",
            "quote_summary": "Audit: A$750 (or Free 5-notice pilot) | Setup: A$2,300 | MRR: A$1,450/mo",
        },
    },
    "Gulf": {
        "mid_plus": {
            "tier_label": "Tier 2 UAE / GCC Mid-Market",
            "currency": "AED",
            "audit_fee": "AED 2,200 (100% credited to setup; Free 5-notice pilot)",
            "setup_fee": "AED 8,500 - 14,000",
            "mrr_range": "AED 4,500 - 7,500/mo",
            "recommended_mrr": "AED 5,500/mo",
            "quote_summary": "Audit: AED 2,200 (or Free pilot) | Setup: AED 10,000 | MRR: AED 5,500/mo",
        },
        "std": {
            "tier_label": "Tier 2 UAE / GCC Independent",
            "currency": "AED",
            "audit_fee": "AED 1,300 (or Free 5-notice diagnostic)",
            "setup_fee": "AED 4,500 - 7,500",
            "mrr_range": "AED 2,200 - 3,800/mo",
            "recommended_mrr": "AED 3,100/mo",
            "quote_summary": "Audit: AED 1,300 (or Free pilot) | Setup: AED 5,500 | MRR: AED 3,100/mo",
        },
    },
    "South America": {
        "mid_plus": {
            "tier_label": "Tier 2 LATAM Operator",
            "currency": "USD",
            "audit_fee": "$350 (or Free 5-notice diagnostic)",
            "setup_fee": "$1,500 - $2,800",
            "mrr_range": "$750 - $1,400/mo",
            "recommended_mrr": "$950/mo",
            "quote_summary": "Audit: $350 (or Free pilot) | Setup: $1,800 | MRR: $950/mo",
        },
        "std": {
            "tier_label": "Tier 2 LATAM Independent",
            "currency": "USD",
            "audit_fee": "$250 - $450 (or Free 5-notice diagnostic)",
            "setup_fee": "$1,200 - $2,200",
            "mrr_range": "$550 - $1,100/mo",
            "recommended_mrr": "$800/mo",
            "quote_summary": "Audit: $300 (or Free pilot) | Setup: $1,400 | MRR: $800/mo",
        },
    },
    "India": {
        "mid_plus": {
            "tier_label": "Tier 3 India CHA / Forwarder",
            "currency": "INR",
            "audit_fee": "Free 5-10 notice diagnostic (or INR 15,000 credited to setup)",
            "setup_fee": "INR 65,000 - 1,10,000",
            "mrr_range": "INR 35,000 - 60,000/mo",
            "recommended_mrr": "INR 45,000/mo",
            "quote_summary": "Audit: Free 5-notice pilot | Setup: INR 75,000 | MRR: INR 45,000/mo",
        },
        "std": {
            "tier_label": "Tier 3 India Independent CHA",
            "currency": "INR",
            "audit_fee": "Free 5-10 notice diagnostic (or INR 12,000 credited to setup)",
            "setup_fee": "INR 45,000 - 75,000",
            "mrr_range": "INR 25,000 - 45,000/mo",
            "recommended_mrr": "INR 35,000/mo",
            "quote_summary": "Audit: Free 5-notice pilot | Setup: INR 55,000 | MRR: INR 35,000/mo",
        },
    },
}


def suggest_lead_pricing_quote(
    region: str | None,
    estimated_size: str | None = "",
    operator_type: str | None = "",
    icp_score: int = 80,
) -> dict[str, Any]:
    """
    Calculates tailored Audit Fee, One-Time Setup Fee, and MRR quote guidance
    in each lead's local currency (USD, GBP, EUR, AUD, AED, INR).
    """
    reg = (region or "US").strip()
    bands = REGION_QUOTE_BANDS.get(reg, REGION_QUOTE_BANDS["US"])
    size_low = (estimated_size or "").lower()
    is_mid_plus = any(tok in size_low for tok in ("50-150", "50-200", "80-", "100-", "mid-market")) or icp_score >= 90
    return dict(bands["mid_plus"] if is_mid_plus else bands["std"])


def extract_invoice_hints_from_text(text: str) -> dict[str, Any]:
    """Quick deterministic extractor for uploaded carrier D&D invoice text snippets."""
    amt_m = re.search(r"(?:total\s+due|invoice\s+amount|demurrage\s+total|amount)\s*[:\$]?\s*\$?\s*([\d,]+(?:\.\d{2})?)", text, re.IGNORECASE)
    billed_usd = float(amt_m.group(1).replace(",", "")) if amt_m else 0.0
    days_m = re.search(r"(\d{1,2})\s*(?:billable|chargeable|billed)\s*days?", text, re.IGNORECASE)
    billed_days = int(days_m.group(1)) if days_m else None
    return {"billed_usd": billed_usd, "billed_days": billed_days}
