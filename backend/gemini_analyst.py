"""
pyTan Maritime — Gemini AI Lead Intelligence & Qualification Engine
Uses Gemini 3.8 Flash (structured JSON output) to evaluate every prospect's
LinkedIn snippet + scraped company website text so the operator never has to
spend time guessing whether to message someone.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

GEMINI_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "is_qualified": {"type": "BOOLEAN"},
        "person_name_clean": {"type": "STRING"},
        "role_clean": {"type": "STRING"},
        "company_name_clean": {"type": "STRING"},
        "operator_type": {"type": "STRING"},
        "estimated_size": {"type": "STRING"},
        "confidence_score": {"type": "INTEGER"},
        "reject_reason": {"type": "STRING"},
        "demurrage_pain_thesis": {"type": "STRING"},
        "proof_signals": {"type": "ARRAY", "items": {"type": "STRING"}},
        "linkedin_connect_note": {"type": "STRING"},
        "linkedin_followup_dm": {"type": "STRING"},
        "cold_email_subject": {"type": "STRING"},
        "cold_email_body": {"type": "STRING"},
        "whatsapp_message": {"type": "STRING"},
    },
    "required": [
        "is_qualified",
        "person_name_clean",
        "role_clean",
        "company_name_clean",
        "operator_type",
        "estimated_size",
        "confidence_score",
        "reject_reason",
        "demurrage_pain_thesis",
        "proof_signals",
        "linkedin_connect_note",
        "linkedin_followup_dm",
        "cold_email_subject",
        "cold_email_body",
        "whatsapp_message",
    ],
}


def get_gemini_status() -> dict[str, Any]:
    load_dotenv(ENV_PATH, override=True)
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    return {"enabled": bool(key), "model": model}


def _gemini_model_candidates(primary: str) -> list[str]:
    ordered = [primary, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
    deduped: list[str] = []
    for m in ordered:
        if m and m not in deduped:
            deduped.append(m)
    return deduped


async def analyze_lead_with_gemini(
    dm_name: str,
    dm_role: str,
    company: str,
    port_hub: str,
    country: str,
    region: str,
    linkedin_url: str,
    snippet: str,
    website_url: str,
    website_text: str,
    email: str,
    mx_valid: bool,
    whatsapp_number: str,
) -> dict[str, Any] | None:
    """
    Deeply evaluates a prospect against our Ideal Customer Profile using Gemini.
    Returns structured qualification + bespoke hyper-personalized outreach copy,
    or None if GEMINI_API_KEY is unset or all fallback models fail.
    """
    load_dotenv(ENV_PATH, override=True)
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    primary_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    if not api_key:
        return None

    site_excerpt = (website_text or "")[:6000].strip() or "NO WEBSITE CONTENT AVAILABLE"

    prompt = f"""You are the Lead Qualification Director for pyTan Maritime — an automation platform that reads ocean carrier Arrival Notice PDFs, verifies container ISO 6346 IDs, tracks Last Free Days (Demurrage) & Empty Return Detention clocks, sends WhatsApp drayage alerts, and builds carrier dispute dossier PDFs.

Evaluate this prospect strictly so our founder NEVER wastes time messaging a bad fit.

IDEAL CUSTOMER PROFILE (MUST PASS ALL):
1. Authority-level decision-maker (Owner, Founder, Managing Director, Director, President, Partner, VP, General Manager, Operations Manager, Head of Imports/Logistics, Licensed Customs Broker) at an INDEPENDENT, MID-MARKET (roughly 10-200 staff) Ocean Freight Forwarder, NVOCC, Customs Broker / CHA, or Port Container Drayage carrier. Reject junior analysts, coordinators, interns, or generic "Specialist" titles without management authority.
2. MUST NOT be a Tier-1 enterprise giant or terminal conglomerate (e.g., DHL, Kuehne+Nagel, DSV, Expeditors, C.H. Robinson, Maersk, MSC, CMA CGM, Hapag-Lloyd, DB Schenker, Nippon Express, CEVA, Geodis, Flexport, DP World, APM Terminals, PSA, Senator, Karl Gross, Rhenus, Dachser, Yusen, Kintetsu, Mainfreight, Toll, Agility, Aramex, Sinotrans, Savino Del Bene, JAS, Averitt, XPO, JB Hunt, Evans/West Motor mega-networks if enterprise).
3. MUST NOT be a non-maritime company (cosmetics, retail, pure software SaaS vendor, recruiting/staffing agency, domestic parcel courier, solo consultant without a freight operation).
4. MUST have a real human name (not a job title) and a real identifiable company brand name. Reject descriptive phrases or topics (e.g., "International Freight", "Asset-Based Drayage Carrier", "Licensed Customs Broker", "EU Customs & International Trade") unless an actual named private company is proven in the snippet/website.

PROSPECT DATA:
- Candidate Name: {dm_name}
- Candidate Headline/Role: {dm_role}
- Parsed Company: {company}
- Target Port Hub: {port_hub} ({country}, {region})
- LinkedIn URL: {linkedin_url}
- Search Snippet: {snippet}
- Resolved Website: {website_url or "None"}
- Verified Email: {email + (" (DNS MX Valid)" if mx_valid else "") if email else "None"}
- Phone/WhatsApp: {whatsapp_number or "None"}

SCRAPED COMPANY WEBSITE TEXT:
{site_excerpt}

INSTRUCTIONS:
- Set is_qualified = true ONLY if you are genuinely confident this is a real decision-maker at an independent mid-market ocean freight / customs / port drayage company. If unsure, generic, giant, or non-maritime, set is_qualified = false and explain in reject_reason.
- Extract clean person_name_clean, role_clean, company_name_clean, operator_type (e.g., "Independent Ocean Forwarder", "Customs Broker & Forwarder", "Port Container Drayage", "NVOCC & Reefer Specialist"), and estimated_size (e.g., "20-60 staff (Independent)" or "Enterprise Giant").
- Write demurrage_pain_thesis: 1 crisp sentence explaining specifically why THIS company suffers from Arrival Notice / LFD / Detention headaches based on their actual services/ports on their site.
- List 2-4 concise proof_signals found on their site/profile (e.g., "Handles FCL & Reefer imports", "BIFA Licensed", "Operates at Felixstowe & Southampton", "Uses manual email dispatch").
- Write linkedin_connect_note: MUST be <= 190 characters total (strict LinkedIn free account limit!). Natural, zero hype, mentions first name and a real detail about their company/port.
- Write linkedin_followup_dm: 2-3 short conversational sentences for AFTER they accept, offering a free 7-day / 30-container historical demurrage audit or 2-minute tailored demo.
- Write cold_email_subject & cold_email_body: Natural, specific B2B email under 115 words referencing a real detail from their website/port, ending with: "If this isn't relevant to {{company}}, just reply 'stop' and I won't follow up."
- Write whatsapp_message: Short, polite 2-sentence WhatsApp message tailored to their port/company.
"""

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.25,
            "responseMimeType": "application/json",
            "responseSchema": GEMINI_SCHEMA,
        },
    }

    async with httpx.AsyncClient(timeout=12.0) as client:
        for candidate_model in _gemini_model_candidates(primary_model):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{candidate_model}:generateContent"
            try:
                resp = await client.post(url, params={"key": api_key}, json=payload)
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

                # Hard safety enforcement on LinkedIn 200-char note limit
                note = (parsed.get("linkedin_connect_note") or "").strip()
                if len(note) > 200:
                    note = note[:196].rsplit(" ", 1)[0].rstrip(" ,;:-") + "..."
                parsed["linkedin_connect_note"] = note
                parsed["model_used"] = candidate_model
                return parsed
            except Exception:
                continue
    return None
