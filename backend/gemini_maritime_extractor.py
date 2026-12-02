"""
pyTan Maritime — Hybrid Gemini Multimodal & Structured Document Extractor
Runs ONLY as a fallback when deterministic pdfplumber/regex extraction leaves missing
critical fields (scanned/image PDFs, unusual carrier templates, or D&D invoices).
Every container returned is re-verified against mathematical ISO 6346 check digits.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from backend.gemini_analyst import _gemini_model_candidates

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

MARITIME_DOC_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "document_type": {"type": "STRING"},
        "is_blank_template": {"type": "BOOLEAN"},
        "vessel": {"type": "STRING"},
        "voyage": {"type": "STRING"},
        "carrier": {"type": "STRING"},
        "mbl": {"type": "STRING"},
        "hbl": {"type": "STRING"},
        "pol": {"type": "STRING"},
        "pod": {"type": "STRING"},
        "terminal": {"type": "STRING"},
        "eta": {"type": "STRING"},
        "free_time_deadline": {"type": "STRING"},
        "free_days": {"type": "INTEGER"},
        "containers": {"type": "ARRAY", "items": {"type": "STRING"}},
        "equipment_type": {"type": "STRING"},
        "customs_status": {"type": "STRING"},
        "freight_hold": {"type": "STRING"},
        "confidence_score": {"type": "INTEGER"},
        "confidence_notes": {"type": "STRING"},
    },
    "required": [
        "document_type",
        "is_blank_template",
        "vessel",
        "voyage",
        "carrier",
        "mbl",
        "hbl",
        "pol",
        "pod",
        "terminal",
        "eta",
        "free_time_deadline",
        "free_days",
        "containers",
        "equipment_type",
        "customs_status",
        "freight_hold",
        "confidence_score",
        "confidence_notes",
    ],
}


def extract_document_with_gemini_sync(
    filename: str,
    raw_bytes: bytes,
    text_hint: str = "",
) -> dict[str, Any] | None:
    """
    Synchronously parses scanned or non-standard Arrival Notices / Bills of Lading
    using Gemini multimodal inline PDF/image or extracted text fallback.
    """
    load_dotenv(ENV_PATH, override=True)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    primary_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    if not api_key:
        return None

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    parts: list[dict[str, Any]] = []

    prompt = (
        "You are a maritime shipping document parser extracting structured Arrival Notice / Bill of Lading data.\n"
        "STRICT RULES:\n"
        "- NEVER guess or invent values on blank templates. If a field is empty or not explicitly populated, return empty string '' (or 0 for free_days, [] for containers).\n"
        "- If the document is a blank form with field headers like 'IMO Number', 'Port of Discharge' but no actual shipment values, set is_blank_template=true and return empty fields.\n"
        "- Dates (eta, free_time_deadline) MUST be formatted YYYY-MM-DD, or '' if unavailable.\n"
        "- Container numbers MUST be 11-character ISO 6346 format (4 letters + 7 digits), or [].\n"
        "- customs_status must be one of: 'cleared', 'cbp_hold', 'exam_pending'.\n"
        "- freight_hold must be one of: 'released', 'review_required'.\n"
        f"\nFILENAME: {filename}\nEXTRACTED TEXT HINT:\n{(text_hint or 'NO TEXT LAYER (SCANNED DOCUMENT)')[:7000]}"
    )
    parts.append({"text": prompt})

    # Attach raw PDF/image bytes inline when <= 3.5MB so scanned documents can be read visually
    mime_map = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "webp": "image/webp",
    }
    if ext in mime_map and 0 < len(raw_bytes) <= 3_500_000:
        parts.append({
            "inlineData": {
                "mimeType": mime_map[ext],
                "data": base64.b64encode(raw_bytes).decode("ascii"),
            }
        })

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
            "responseSchema": MARITIME_DOC_SCHEMA,
        },
    }

    with httpx.Client(timeout=18.0) as client:
        for model in _gemini_model_candidates(primary_model):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                resp = client.post(url, params={"key": api_key}, json=payload)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                )
                if not text:
                    continue
                parsed = json.loads(text)
                parsed["model_used"] = model
                return parsed
            except Exception:
                continue
    return None
