"""
pyTan Maritime — 1-Click Excel (.xlsx) & CSV Operational Ledger Exporters
Formatted for direct import into CargoWise, Magaya, Google Sheets, and accounting desks.
"""
from __future__ import annotations

import csv
import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

COLUMNS = [
    ("ID", "id"),
    ("Container", "container"),
    ("Equipment", "equipment_type"),
    ("Carrier", "carrier"),
    ("Vessel", "vessel"),
    ("Voyage", "voyage"),
    ("MBL", "mbl"),
    ("HBL", "hbl"),
    ("POL", "pol"),
    ("POD", "pod"),
    ("Terminal", "terminal"),
    ("ETA", "eta"),
    ("Demurrage LFD", "deadline"),
    ("LFD Source", "deadline_source"),
    ("Days Left", "days_left"),
    ("Detention Days Left", "detention_days_left"),
    ("Daily Tariff (USD)", "daily_tariff_usd"),
    ("Accrued Exposure (USD)", "accrued_exposure_usd"),
    ("Customs Status", "customs_status"),
    ("Freight Hold", "freight_hold"),
    ("Status", "status"),
    ("Validation Findings", "failures"),
    ("Source File", "source_file"),
]


def export_shipments_csv(shipments: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([label for label, _ in COLUMNS])
    for s in shipments:
        row = []
        for _, key in COLUMNS:
            val = s.get(key)
            if isinstance(val, list):
                val = " | ".join(str(x) for x in val)
            row.append("" if val is None else val)
        writer.writerow(row)
    return buf.getvalue().encode("utf-8-sig")


def export_shipments_xlsx(shipments: list[dict[str, Any]], workspace_id: str = "default") -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Active Container Ledger"

    header_fill = PatternFill(start_color="1B1D21", end_color="1B1D21", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="EFECE6")
    alert_fill = PatternFill(start_color="FDECEC", end_color="FDECEC", fill_type="solid")

    # Header row
    ws.append([label for label, _ in COLUMNS])
    for col_idx in range(1, len(COLUMNS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.freeze_panes = "A2"

    for s in shipments:
        row_vals = []
        for _, key in COLUMNS:
            val = s.get(key)
            if isinstance(val, list):
                val = " | ".join(str(x) for x in val)
            row_vals.append("" if val is None else val)
        ws.append(row_vals)
        if s.get("status") in {"exception", "critical"}:
            r_num = ws.max_row
            for col_idx in range(1, len(COLUMNS) + 1):
                ws.cell(row=r_num, column=col_idx).fill = alert_fill

    # Auto-fit column widths reasonably
    for col_idx, (label, _) in enumerate(COLUMNS, 1):
        col_letter = ws.cell(row=1, column=col_idx).column_letter
        ws.column_dimensions[col_letter].width = max(14, min(36, len(label) + 6))

    # Sheet 2: Exceptions Only
    ws_ex = wb.create_sheet(title="Exception Gate Queue")
    ws_ex.append([label for label, _ in COLUMNS])
    for col_idx in range(1, len(COLUMNS) + 1):
        c = ws_ex.cell(row=1, column=col_idx)
        c.fill = header_fill
        c.font = header_font
    for s in shipments:
        if s.get("status") == "exception":
            ws_ex.append([
                " | ".join(s.get(k, [])) if isinstance(s.get(k), list) else (s.get(k) or "")
                for _, k in COLUMNS
            ])

    # Sheet 3: Workspace Summary
    ws_sum = wb.create_sheet(title="Executive Summary")
    ws_sum.append(["Metric", "Value"])
    ws_sum.append(["Workspace", workspace_id])
    ws_sum.append(["Total Containers Tracked", len(shipments)])
    ws_sum.append(["Exceptions Requiring Human Review", sum(1 for s in shipments if s.get("status") == "exception")])
    ws_sum.append(["Critical / Urgent LFD Units", sum(1 for s in shipments if s.get("status") in {"critical", "urgent"})])
    ws_sum.append(["Accrued Demurrage Exposure (USD)", sum(s.get("accrued_exposure_usd", 0) for s in shipments)])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
