"""
pyTan Maritime Document Intelligence Engine — v2.0
Table-aware multi-container PDF/EML/TXT extractor with strict ISO 6346
equipment-category + check-digit validation, watermark-noise detection,
derived Last Free Day calculation, dual-clock tariff math, and FMC OSRA 2022
dispute packet generation.
"""
from __future__ import annotations

import email as email_lib
import io
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

import pdfplumber

from backend.gemini_maritime_extractor import extract_document_with_gemini_sync
from backend.tariffs import calculate_regional_tariff

# ISO 6346 letter-to-numeric table (omits 11, 22, 33)
ISO_LETTER_VALUES: dict[str, int] = {
    "A": 10, "B": 12, "C": 13, "D": 14, "E": 15, "F": 16, "G": 17, "H": 18, "I": 19,
    "J": 20, "K": 21, "L": 23, "M": 24, "N": 25, "O": 26, "P": 27, "Q": 28, "R": 29,
    "S": 30, "T": 31, "U": 32, "V": 34, "W": 35, "X": 36, "Y": 37, "Z": 38,
}

CARRIER_PREFIX_MAP: dict[str, str] = {
    "MSCU": "MSC", "MEDU": "MSC", "MSMU": "MSC",
    "MAEU": "MAERSK", "MRKU": "MAERSK", "MRSU": "MAERSK", "MSKU": "MAERSK", "SEGU": "MAERSK",
    "CMAU": "CMA CGM", "CGMU": "CMA CGM", "APZU": "CMA CGM",
    "ONEU": "ONE", "NYKU": "ONE", "MOLU": "ONE", "KKFU": "ONE",
    "HLCU": "HAPAG-LLOYD", "HLXU": "HAPAG-LLOYD", "UACU": "HAPAG-LLOYD",
    "ZIMU": "ZIM", "ZCSU": "ZIM",
    "EGHU": "EVERGREEN", "EISU": "EVERGREEN", "EMCU": "EVERGREEN", "EGLV": "EVERGREEN",
    "COSU": "COSCO", "CBHU": "COSCO", "CSNU": "COSCO",
    "OOLU": "OOCL", "YMLU": "YANG MING", "TRHU": "TRITON (LEASED)", "TCNU": "TRITON (LEASED)",
    "TCLU": "TRITON (LEASED)", "TEMU": "TEXTAINER", "TGHU": "TEXTAINER", "ABCU": "CARRIER CONTAINER",
}

SCAC_MAP: dict[str, str] = {
    "MAEU": "MAERSK", "MSCU": "MSC", "CMDU": "CMA CGM", "HLCU": "HAPAG-LLOYD",
    "ONEY": "ONE", "EGLV": "EVERGREEN", "COSU": "COSCO", "OOLU": "OOCL",
    "ZIMU": "ZIM", "YMLU": "YANG MING", "HDMU": "HMM",
}

# Strict ISO 6346: 3 owner letters + category (U=freight, J=detachable, Z=trailer, R=reefer) + 7 digits
STRICT_CONTAINER_RE = re.compile(r"\b([A-Z]{3}[UJZR])\s?(\d{6})\s?(\d)\b")
# Watermark-corrupted container (e.g. Maersk "TRUE COPY" bleed: TRHU399927T0)
WATERMARK_CONTAINER_RE = re.compile(r"\b([A-Z]{3}[UJZR])(\d{6})([A-Z])(\d)\b")

HEADER_STOPWORDS = {
    "IMO NUMBER", "CALL SIGN", "MMSI", "VOYAGE NO", "VOYAGE NUMBER",
    "PLACE OF RECEIPT", "PORT OF LOADING", "PORT OF DISCHARGE", "PLACE OF DELIVERY",
    "ETA PORT OF DISCHARGE", "FINAL PLACE OF DELIVERY", "VESSEL NAME",
}


def compute_iso6346_check_digit(first_ten: str) -> int:
    total = 0
    for i, ch in enumerate(first_ten):
        val = int(ch) if ch.isdigit() else ISO_LETTER_VALUES[ch]
        total += val * (2 ** i)
    return (total % 11) % 10


def validate_iso6346(container_id: str | None) -> dict[str, Any]:
    if not container_id:
        return {"valid": False, "clean_id": None, "reason": "container_id missing from document"}
    clean = re.sub(r"\s+", "", container_id).upper()
    if not re.match(r"^[A-Z]{3}[UJZR]\d{7}$", clean):
        return {
            "valid": False,
            "clean_id": clean,
            "reason": f"container_id '{clean}' fails ISO 6346 structure (expected 3 owner letters + U/J/Z/R + 7 digits)",
        }
    expected = compute_iso6346_check_digit(clean[:10])
    actual = int(clean[10])
    if expected != actual:
        return {
            "valid": False,
            "clean_id": clean,
            "expected_check_digit": expected,
            "reason": f"ISO 6346 check-digit mismatch for '{clean}' (got {actual}, expected {expected})",
        }
    return {"valid": True, "clean_id": clean, "reason": None}


def parse_date_flexible(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip().replace(",", "")
    fmts = [
        "%Y-%m-%d", "%d-%b-%y", "%d-%b-%Y", "%d %b %Y", "%b %d %Y", "%B %d %Y",
        "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%m-%d-%Y", "%d/%m/%y", "%m/%d/%y",
    ]
    for fmt in fmts:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def days_remaining(iso_date: str | None) -> int | None:
    if not iso_date:
        return None
    try:
        target = datetime.strptime(iso_date, "%Y-%m-%d").date()
        return (target - date.today()).days
    except ValueError:
        return None


def infer_carrier(text: str, container_id: str | None = None) -> str:
    scac_match = re.search(r"\bSCAC\s*[:\-]?\s*([A-Z]{4})\b", text, re.IGNORECASE)
    if scac_match:
        code = scac_match.group(1).upper()
        if code in SCAC_MAP:
            return SCAC_MAP[code]

    carrier_line = re.search(
        r"(?:^|\n)\s*Carrier\s*\n\s*([A-Z][A-Z0-9 \-&]+?)(?:\n|$)", text, re.IGNORECASE
    )
    if carrier_line:
        val = carrier_line.group(1).strip()
        if val.upper() not in HEADER_STOPWORDS and len(val) <= 32:
            return val.upper()

    for name in ["MAERSK", "CMA CGM", "MSC", "HAPAG-LLOYD", "EVERGREEN", "COSCO", "OOCL", "ZIM", "YANG MING", "HMM"]:
        if re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE):
            return name

    if container_id and len(container_id) >= 4:
        return CARRIER_PREFIX_MAP.get(container_id[:4].upper(), container_id[:4].upper())
    return "UNKNOWN"


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> tuple[str, int, list[list[list[str | None]]]]:
    tables: list[list[list[str | None]]] = []
    pages_text: list[str] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        page_count = len(pdf.pages)
        for page in pdf.pages:
            txt = page.extract_text() or ""
            pages_text.append(txt)
            page_tables = page.extract_tables() or []
            for t in page_tables:
                tables.append(t)
    return "\n\n".join(pages_text), page_count, tables


def extract_text_and_pdfs_from_eml(eml_bytes: bytes) -> tuple[str, list[tuple[str, bytes]]]:
    msg = email_lib.message_from_bytes(eml_bytes)
    body_parts: list[str] = []
    pdf_attachments: list[tuple[str, bytes]] = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            fname = part.get_filename() or ""
            payload = part.get_payload(decode=True)
            if not payload:
                continue
            if ctype == "application/pdf" or fname.lower().endswith(".pdf"):
                pdf_attachments.append((fname or "attachment.pdf", payload))
            elif ctype == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                charset = part.get_content_charset() or "utf-8"
                body_parts.append(payload.decode(charset, errors="replace"))
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            body_parts.append(payload.decode(msg.get_content_charset() or "utf-8", errors="replace"))
    return "\n".join(body_parts), pdf_attachments


def _extract_table_value(tables: list[list[list[str | None]]], label_keywords: list[str]) -> str | None:
    for table in tables:
        for r_idx, row in enumerate(table):
            if not row:
                continue
            for c_idx, cell in enumerate(row):
                if not cell:
                    continue
                lines = [ln.strip() for ln in cell.splitlines() if ln.strip()]
                if not lines:
                    continue
                header_line = re.sub(r"\s+", " ", lines[0]).strip()
                # Ignore long legal boilerplate paragraphs that happen to mention "port of discharge"
                if len(header_line) > 48:
                    continue
                header_lower = header_line.lower()
                if any(k in header_lower for k in label_keywords):
                    # Case A: Label and value in same cell separated by newline
                    if len(lines) >= 2:
                        candidate = re.sub(r"\s+", " ", lines[1]).strip()
                        if candidate.upper() not in HEADER_STOPWORDS and len(candidate) <= 64:
                            return candidate
                    # Case B: Value in next row same column
                    if r_idx + 1 < len(table) and c_idx < len(table[r_idx + 1]):
                        below = (table[r_idx + 1][c_idx] or "").strip()
                        if below and below.upper() not in HEADER_STOPWORDS and len(below) <= 64:
                            return re.sub(r"\s+", " ", below)
    return None


def _extract_containers(text: str) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}

    # 1. Strict ISO 6346 matches
    for m in STRICT_CONTAINER_RE.finditer(text):
        cid = f"{m.group(1)}{m.group(2)}{m.group(3)}"
        if cid in found:
            continue
        ctx = text[m.start(): min(len(text), m.end() + 90)]
        eq_match = re.search(r"\b(20|40|45)\s?['’]?\s?(DC|DRY|HC|HQ|GP|RF|REEFER|OT|FR|DURY)\b", ctx, re.IGNORECASE)
        eq_type = "40HC"
        if eq_match:
            size = eq_match.group(1)
            kind = eq_match.group(2).upper().replace("DURY", "DRY").replace("DRY", "DC").replace("REEFER", "RF").replace("HQ", "HC")
            eq_type = f"{size}{kind}"
        seal_match = re.search(r"(?:SEAL\s*(?:NO\.?)?\s*[:\-]?\s*|ML-[A-Z0-9\-]+)([A-Z0-9\-]{5,15})", ctx, re.IGNORECASE)
        seal_no = seal_match.group(0).replace("SEAL NO:", "").replace("Shipper Seal :", "").strip() if seal_match else None
        iso = validate_iso6346(cid)
        found[cid] = {
            "container_id": cid,
            "equipment_type": eq_type,
            "seal_no": seal_no,
            "iso_valid": iso["valid"],
            "iso_reason": iso["reason"],
            "watermark_repaired": False,
        }

    # 2. Watermark-corrupted container IDs (e.g. TRHU399927T0 -> TRHU3999270)
    for m in WATERMARK_CONTAINER_RE.finditer(text):
        raw_token = m.group(0)
        repaired = f"{m.group(1)}{m.group(2)}{m.group(4)}"
        if repaired in found:
            continue
        iso = validate_iso6346(repaired)
        found[repaired] = {
            "container_id": repaired,
            "equipment_type": "20DC" if "20" in text[m.end(): m.end() + 45] else "40HC",
            "seal_no": None,
            "iso_valid": iso["valid"],
            "iso_reason": (
                f"Watermark-noise repaired from '{raw_token}' → '{repaired}' (ISO 6346 check digit verified)"
                if iso["valid"]
                else f"Corrupted token '{raw_token}' fails ISO 6346 validation"
            ),
            "watermark_repaired": True,
            "raw_token": raw_token,
        }

    return list(found.values())


def _extract_vessel_and_voyage(text: str, tables: list[list[list[str | None]]]) -> tuple[str | None, str | None]:
    # 1. Table-aware check first (Fresa Arrival Notice & Ocean B/L)
    tbl_val = _extract_table_value(tables, ["vessel name (arriving)", "vessel name", "vessel / voyage"])
    if tbl_val:
        if "/" in tbl_val:
            parts = [p.strip() for p in tbl_val.split("/", 1)]
            return parts[0], parts[1] if len(parts) > 1 else None
        voy = _extract_table_value(tables, ["voyage number", "voyage no"])
        return tbl_val, voy

    # 2. Next-line tabular pattern (Maersk B/L: "Vessel (see clause 1 + 19) Voyage No. ...\nSANTA INES 516N")
    next_line = re.search(
        r"Vessel(?:\s*\([^\)]+\)|\s*Name(?:\s*\(arriving\))?)?\s+Voyage[^\n]*\n\s*([A-Z][A-Z0-9 \-]{2,28}?)\s+((?=[A-Z0-9]*\d)[0-9A-Z]{2,10})\b",
        text,
        re.IGNORECASE,
    )
    if next_line:
        v = next_line.group(1).strip()
        if v.upper() not in HEADER_STOPWORDS:
            return v, next_line.group(2).strip()

    # 3. Inline colon pattern (email notices)
    inline = re.search(
        r"(?:Vessel(?:\s*Name)?|V/V)\s*[:\-]\s*([A-Z0-9][A-Z0-9 \.\-]{2,34}?)(?:\n|,|;|\(|$)",
        text,
        re.IGNORECASE,
    )
    if inline:
        v = inline.group(1).strip()
        if v.upper() not in HEADER_STOPWORDS:
            voy_m = re.search(r"Voyage(?:\s*(?:No\.?|Number|Reference))?\s*[:\-]\s*([A-Z0-9\-]{2,12})", text, re.IGNORECASE)
            return v, voy_m.group(1).strip() if voy_m else None

    return None, None


def _extract_ports(text: str, tables: list[list[list[str | None]]]) -> tuple[str | None, str | None]:
    pod = _extract_table_value(tables, ["port of discharge"])
    pol = _extract_table_value(tables, ["port of loading"])

    # Next-line paired header (Maersk B/L: "Port of Loading Port of Discharge Place of Delivery...\nSantos Taichung")
    if not pod:
        pair = re.search(
            r"Port\s+of\s+Loading\s+Port\s+of\s+Discharge[^\n]*\n\s*([A-Za-z][A-Za-z \-,]{2,26}?)\s+([A-Za-z][A-Za-z \-,]{2,26}?)(?:\s{2,}|\n|$)",
            text,
            re.IGNORECASE,
        )
        if pair:
            pol = pol or pair.group(1).strip()
            pod = pair.group(2).strip()

    # Standard colon pattern
    if not pod:
        m = re.search(
            r"(?:Port\s*of\s*Discharge|POD|Discharge\s*Port)\s*[:\-]\s*([A-Z][A-Za-z0-9\s,\(\)\/\.]{2,42}?)(?:\n|;|$)",
            text,
            re.IGNORECASE,
        )
        if m and m.group(1).strip().upper() not in HEADER_STOPWORDS:
            pod = m.group(1).strip()

    if not pol:
        m = re.search(
            r"(?:Port\s*of\s*Loading|POL)\s*[:\-]\s*([A-Z][A-Za-z0-9\s,\(\)\/\.]{2,42}?)(?:\n|;|$)",
            text,
            re.IGNORECASE,
        )
        if m and m.group(1).strip().upper() not in HEADER_STOPWORDS:
            pol = m.group(1).strip()

    return pol, pod


def _extract_dates_and_free_time(text: str, tables: list[list[list[str | None]]]) -> dict[str, Any]:
    date_pat = r"(\d{4}-\d{2}-\d{2}|\d{1,2}-[A-Za-z]{3}-\d{2,4}|\d{1,2}[\/\-]\d{1,2}[\/\-]\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})"

    eta_raw = _extract_table_value(tables, ["eta port of discharge", "estimated time of arrival"])
    if not eta_raw:
        m = re.search(rf"(?:ETA(?:\s*Port\s*of\s*Discharge)?|Estimated\s*Time\s*of\s*Arrival)\s*[:\-]?\s*{date_pat}", text, re.IGNORECASE)
        if m:
            eta_raw = m.group(1)
    eta_iso = parse_date_flexible(eta_raw)

    lfd_raw = _extract_table_value(tables, ["last free date", "last free day", "free time deadline"])
    if not lfd_raw:
        m = re.search(
            rf"(?:Free\s*Time\s*(?:Expires?|Deadline|Expiry|Allowed\s*Until)|Free\s*Days\s*Until|Last\s*Free\s*(?:Day|Date)(?:\s*\(LFD\))?|L\.?F\.?D\.?)\s*[:\-]\s*{date_pat}",
            text,
            re.IGNORECASE,
        )
        if m:
            lfd_raw = m.group(1)
    lfd_iso = parse_date_flexible(lfd_raw)

    # Free days rule in footnotes (e.g. "Free Days FCL– 5 Days (NON-DG)")
    free_days_match = re.search(
        r"(?:Free\s*(?:Time\s*allowed|Days(?:\s*FCL)?)\s*[:\-–—]?\s*)(\d{1,2})\s*(?:calendar\s+|working\s+)?days?",
        text,
        re.IGNORECASE,
    )
    free_days = int(free_days_match.group(1)) if free_days_match else 5

    deadline_source = "explicit"
    if not lfd_iso and eta_iso:
        eta_dt = datetime.strptime(eta_iso, "%Y-%m-%d").date()
        lfd_iso = (eta_dt + timedelta(days=free_days)).strftime("%Y-%m-%d")
        deadline_source = f"derived_eta_plus_{free_days}d"

    return {
        "eta": eta_iso,
        "free_time_deadline": lfd_iso,
        "free_days": free_days,
        "deadline_source": deadline_source if lfd_iso else "missing",
    }


def _extract_bl_numbers(text: str, tables: list[list[list[str | None]]]) -> tuple[str | None, str | None]:
    mbl = _extract_table_value(tables, ["mbl no", "carrier bl"])
    hbl = _extract_table_value(tables, ["hbl no"])

    if not mbl:
        m = re.search(r"(?:MBL\s*No\.?|B/L\s*No\.?|Bill\s*of\s*Lading\s*No\.?)\s*[:\-]?\s*([A-Z0-9]{6,22})", text, re.IGNORECASE)
        if m:
            mbl = m.group(1).strip()
    if not hbl:
        m = re.search(r"HBL\s*No\.?(?:\(s\))?\s*[:\-]?\s*([A-Z0-9]{6,22})", text, re.IGNORECASE)
        if m:
            hbl = m.group(1).strip()
    return mbl, hbl


def tariff_rate_usd(equipment_type: str, pod: str | None) -> int:
    return calculate_regional_tariff(pod, equipment_type, days_overdue=0)["daily_rate_usd"]


def extract_maritime_document(
    filename: str,
    raw_bytes: bytes,
    enable_ai_fallback: bool = True,
) -> dict[str, Any]:
    """
    Universal entry point for PDF, EML, TXT, CSV, or scanned image maritime documents.
    Runs deterministic pdfplumber + ISO 6346 extraction first, then triggers
    Gemini multimodal fallback if scanned/low-confidence fields remain missing.
    """
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "txt"
    tables: list[list[list[str | None]]] = []
    page_count = 1

    if ext == "pdf":
        text, page_count, tables = extract_text_from_pdf_bytes(raw_bytes)
    elif ext == "eml":
        body_text, pdf_attachments = extract_text_and_pdfs_from_eml(raw_bytes)
        combined = [body_text]
        for _, pdf_b in pdf_attachments:
            ptxt, pcnt, ptbls = extract_text_from_pdf_bytes(pdf_b)
            combined.append(ptxt)
            tables.extend(ptbls)
            page_count += pcnt
        text = "\n\n".join(combined)
    elif ext in {"png", "jpg", "jpeg", "webp"}:
        text = ""
    else:
        text = raw_bytes.decode("utf-8", errors="replace")

    vessel, voyage = _extract_vessel_and_voyage(text, tables)
    pol, pod = _extract_ports(text, tables)
    mbl, hbl = _extract_bl_numbers(text, tables)
    dates = _extract_dates_and_free_time(text, tables)
    containers = _extract_containers(text)

    extraction_mode = "deterministic_iso6346"
    ai_filled_fields: list[str] = []

    needs_ai = (
        enable_ai_fallback
        and ext in {"pdf", "png", "jpg", "jpeg", "webp"}
        and (not containers or not dates["free_time_deadline"] or not vessel or len(text.strip()) < 80)
    )
    if needs_ai:
        ai_doc = extract_document_with_gemini_sync(filename, raw_bytes, text_hint=text)
        if ai_doc and not ai_doc.get("is_blank_template"):
            extraction_mode = "hybrid_gemini_iso6346"
            if not vessel and ai_doc.get("vessel"):
                vessel = ai_doc["vessel"].strip().upper()
                ai_filled_fields.append("vessel")
            if not voyage and ai_doc.get("voyage"):
                voyage = ai_doc["voyage"].strip().upper()
            if not pol and ai_doc.get("pol"):
                pol = ai_doc["pol"].strip()
            if not pod and ai_doc.get("pod"):
                pod = ai_doc["pod"].strip()
                ai_filled_fields.append("pod")
            if not mbl and ai_doc.get("mbl"):
                mbl = ai_doc["mbl"].strip().upper()
            if not hbl and ai_doc.get("hbl"):
                hbl = ai_doc["hbl"].strip().upper()
            if not dates["eta"] and ai_doc.get("eta"):
                dates["eta"] = ai_doc["eta"].strip()[:10]
            if not dates["free_time_deadline"] and ai_doc.get("free_time_deadline"):
                dates["free_time_deadline"] = ai_doc["free_time_deadline"].strip()[:10]
                dates["deadline_source"] = "gemini_vision_recovered"
                ai_filled_fields.append("free_time_deadline")
            elif not dates["free_time_deadline"] and ai_doc.get("eta") and int(ai_doc.get("free_days") or 0) > 0:
                try:
                    eta_d = datetime.strptime(ai_doc["eta"][:10], "%Y-%m-%d").date()
                    fd = int(ai_doc["free_days"])
                    dates["free_days"] = fd
                    dates["free_time_deadline"] = (eta_d + timedelta(days=fd)).isoformat()
                    dates["deadline_source"] = f"gemini_eta_plus_{fd}d"
                    ai_filled_fields.append("free_time_deadline")
                except ValueError:
                    pass
            if not containers and ai_doc.get("containers"):
                eq_default = (ai_doc.get("equipment_type") or "40HC").strip().upper()
                recovered: list[dict[str, Any]] = []
                for raw_cid in ai_doc["containers"]:
                    iso = validate_iso6346(raw_cid)
                    clean_id = iso.get("clean_id") or raw_cid.strip().upper()
                    if len(clean_id) >= 4:
                        recovered.append({
                            "container_id": clean_id,
                            "equipment_type": eq_default,
                            "seal_no": None,
                            "iso_valid": bool(iso["valid"]),
                            "iso_reason": iso.get("reason") or "Recovered by Gemini AI & verified by ISO 6346",
                            "watermark_repaired": False,
                        })
                if recovered:
                    containers = recovered
                    ai_filled_fields.append("containers")

    # If no valid ISO container found, create one exception record so compliance gate catches it
    if not containers:
        containers = [{
            "container_id": "MISSING_ID",
            "equipment_type": "40HC",
            "seal_no": None,
            "iso_valid": False,
            "iso_reason": "No ISO 6346 container number detected in document",
            "watermark_repaired": False,
        }]

    records: list[dict[str, Any]] = []
    ts_seed = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")

    for idx, c in enumerate(containers):
        cid = c["container_id"]
        carrier = infer_carrier(text, cid if cid != "MISSING_ID" else None)
        failures: list[str] = []

        if not c["iso_valid"]:
            failures.append(c["iso_reason"])
        elif c.get("watermark_repaired"):
            failures.append(c["iso_reason"])

        if not dates["free_time_deadline"]:
            failures.append("free_time_deadline: missing — CRITICAL: demurrage exposure cannot be calculated")

        if not vessel:
            failures.append("vessel_name: not detected in document")

        if ai_filled_fields:
            failures.append(f"HITL check: Gemini AI recovered {', '.join(ai_filled_fields)} — verify before dispatch")

        dl = dates["free_time_deadline"]
        d_left = days_remaining(dl)
        overdue_days = abs(d_left) if (d_left is not None and d_left < 0) else 0
        tariff = calculate_regional_tariff(pod, c["equipment_type"], days_overdue=overdue_days)
        rate = tariff["daily_rate_usd"]
        accrued = tariff["accrued_usd"]

        if failures:
            status = "exception"
        elif d_left is not None and d_left <= 2:
            status = "critical"
        elif d_left is not None and d_left <= 4:
            status = "urgent"
        else:
            status = "clean"

        accuracy = 100 if not failures else max(30, round((1 - len(failures) / 4) * 100))

        records.append({
            "id": f"MDP-{ts_seed[-6:]}-{idx + 1:02d}",
            "vessel": vessel or "UNASSIGNED VESSEL",
            "voyage": voyage,
            "container": cid,
            "equipment_type": c["equipment_type"],
            "seal_no": c["seal_no"],
            "carrier": carrier,
            "mbl": mbl,
            "hbl": hbl,
            "pol": pol,
            "pod": pod or "UNKNOWN POD",
            "terminal": f"{pod} Container Terminal" if pod else "Unassigned Terminal",
            "eta": dates["eta"],
            "deadline": dl,
            "deadline_source": dates["deadline_source"],
            "free_days": dates["free_days"],
            "days_left": d_left,
            "detention_days_left": (d_left + 4) if d_left is not None else 7,
            "daily_tariff_usd": rate,
            "accrued_exposure_usd": accrued,
            "customs_status": "cbp_hold" if status == "exception" else "cleared",
            "freight_hold": "review_required" if status == "exception" else "released",
            "status": status,
            "accuracy": accuracy,
            "failures": failures,
            "source_file": filename,
            "raw_excerpt": text[:600].strip(),
        })

    return {
        "filename": filename,
        "page_count": page_count,
        "extraction_mode": extraction_mode,
        "ai_filled_fields": ai_filled_fields,
        "containers_detected": len(records),
        "vessel": vessel,
        "voyage": voyage,
        "pol": pol,
        "pod": pod,
        "mbl": mbl,
        "hbl": hbl,
        "eta": dates["eta"],
        "free_time_deadline": dates["free_time_deadline"],
        "deadline_source": dates["deadline_source"],
        "records": records,
    }


def build_dispute_packet(shipment: dict[str, Any]) -> dict[str, Any]:
    """Generates a ready-to-send FMC OSRA 2022 / Carrier Demurrage & Detention Dispute Dossier."""
    pod = shipment.get("pod") or "Destination Port"
    is_us = any(k in pod.upper() for k in ["NEW YORK", "SAVANNAH", "HOUSTON", "BALTIMORE", "LOS ANGELES", "LONG BEACH", "NORFOLK", "US"])
    regulatory_basis = (
        "46 CFR Part 541 (FMC OSRA 2022 Demurrage & Detention Billing Requirements) — "
        "incentive principle requires that charges cannot be assessed when container availability, "
        "terminal appointments, or carrier release notice prevented timely pickup or empty return."
        if is_us
        else "Carrier Tariff & Port Congestion Waiver Protocol — formal request for LFD extension "
        "and demurrage/detention mitigation due to delayed discharge/release notification."
    )
    subject = f"FORMAL DEMURRAGE / DETENTION DISPUTE & WAIVER REQUEST — {shipment['container']} | MBL {shipment.get('mbl') or 'N/A'}"
    body = (
        f"To: {shipment['carrier']} Import Demurrage & Disputes Desk\n"
        f"Re: Container {shipment['container']} ({shipment.get('equipment_type', '40HC')}) | "
        f"Vessel: {shipment['vessel']} | POD: {pod}\n"
        f"MBL / HBL: {shipment.get('mbl') or 'N/A'} / {shipment.get('hbl') or 'N/A'}\n\n"
        f"Dear {shipment['carrier']} Billing & Disputes Team,\n\n"
        f"We formally contest demurrage/detention charges assessed on container {shipment['container']} "
        f"(calculated at ${shipment.get('daily_tariff_usd', 245)}/day; current exposure: ${shipment.get('accrued_exposure_usd', 0):,}).\n\n"
        f"Regulatory & Operational Basis:\n"
        f"- {regulatory_basis}\n"
        f"- Documented Last Free Day: {shipment.get('deadline') or 'Not explicitly stated on Arrival Notice'} "
        f"(Source: {shipment.get('deadline_source', 'carrier notice')}).\n"
        f"- Compliance Audit Findings: {', '.join(shipment.get('failures') or ['Delayed availability / terminal appointment constraint'])}.\n\n"
        f"Requested Resolution:\n"
        f"1. Immediate waiver / credit note for non-compliant demurrage/detention days.\n"
        f"2. Confirmation of revised Last Free Day and release of any financial hold.\n\n"
        f"Prepared via pyTan Maritime Compliance Desk."
    )
    return {
        "shipment_id": shipment["id"],
        "container": shipment["container"],
        "carrier": shipment["carrier"],
        "regulatory_basis": regulatory_basis,
        "subject": subject,
        "body": body,
    }


def build_whatsapp_chase_payload(shipment: dict[str, Any]) -> dict[str, Any]:
    """Generates a concise, zero-fluff WhatsApp operational dispatch message for drayage/CHA teams."""
    d_left = shipment.get("days_left")
    urgency = "OVERDUE — PENALTY ACCRUING" if (d_left is not None and d_left < 0) else f"{d_left}d LEFT BEFORE LFD" if d_left is not None else "LFD MISSING — VERIFY IMMEDIATELY"
    text = (
        f"[DISPATCH ALERT | {urgency}]\n"
        f"Container: {shipment['container']} ({shipment.get('equipment_type', '40HC')})\n"
        f"Vessel: {shipment['vessel']} | Carrier: {shipment['carrier']}\n"
        f"POD / Terminal: {shipment['pod']}\n"
        f"MBL: {shipment.get('mbl') or 'Check DO'} | LFD: {shipment.get('deadline') or 'UNCONFIRMED'}\n"
        f"Daily Demurrage Risk: ${shipment.get('daily_tariff_usd', 245)}/day\n"
        f"Reply with: (1) Gate Appointment Confirmed, (2) Customs/Line Hold, or (3) Chassis/Depot Issue."
    )
    return {
        "shipment_id": shipment["id"],
        "container": shipment["container"],
        "message": text,
        "whatsapp_url": f"https://wa.me/?text={re.sub(r'[^A-Za-z0-9\\-_.~]', lambda m: f'%{ord(m.group(0)):02X}', text)}",
    }
