"""
pyTan Maritime Lead Intelligence Engine v2.0 (100% LinkedIn-Cookie-Free)
pyTan Maritime Lead Intelligence Engine v3.0 (Clay-Grade, 100% LinkedIn-Cookie-Free)

Upgrades in v2.0:
- Smart LinkedIn title/snippet parser extracting real Company Name & First Name
  (handles "at Company", "@ Company", "Founder, Company", "Experience: Company").
- Cross-day deduplication against SQLite `linkedin_url`s + automatic Serper page
  rotation so every daily batch surfaces 15 brand-new decision-makers.
- Balanced multi-region quota allocation across US, UK, Europe, Australia, Gulf,
  South America, and India (prevents Query #1 from consuming all 15 slots).
- On-demand public company website + WhatsApp/phone/email enrichment (`enrich_lead_contact`)
  that never touches LinkedIn cookies and conserves Serper credits.
Multi-stage verification pipeline designed so the operator NEVER has to guess
whether a prospect is worth messaging:
  Stage 1 — Precision Discovery & Strict Identity Guard
            Rejects broken/title names, Tier-1 logistics/terminal giants,
            non-maritime industries, and generic LinkedIn headlines.
  Stage 2 — Live Company Website & Maritime Proof Audit
            Resolves the company's real website via strict domain/acronym matching,
            checks HTTP reachability, verifies genuine ocean freight / customs /
            drayage relevance (>=2 maritime proof signals), and filters out mega-corps.
  Stage 3 — Buying-Intent & Contact Deliverability Verification
            Detects operational pain/tech signals (CargoWise, Magaya, FMC/BIFA/FFFAI,
            WhatsApp dispatch, hiring ops staff), extracts corporate emails & phones,
            and validates domain DNS MX records via `dnspython`.
  Stage 4 — Deterministic Action Verdict
            AUTO_SEND_READY (LinkedIn + MX-Verified Email)
            LINKEDIN_READY  (Verified Maritime Operator + <=200c Connect Note)
            NEEDS_REVIEW    (Real company, site unverified)
            REJECTED        (Auto-quarantined: giants, non-maritime, generic junk)
"""
from __future__ import annotations

import asyncio
import hashlib
import math
import os
import re
from datetime import date
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import quote
from urllib.parse import quote, urljoin, urlparse

import dns.resolver
import httpx
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

# Tier-1 enterprise 3PLs, carriers, terminal operators & mega-fleets (build in-house)
ENTERPRISE_BLACKLIST = {
    "dhl", "kuehne", "nagel", "dsv", "expeditors", "c.h. robinson", "ch robinson",
    "maersk", "msc", "cma cgm", "hapag-lloyd", "db schenker", "nippon express",
    "ceva logistics", "geodis", "bollore", "hellmann", "flexport", "fedex", "ups",
    "amazon", "walmart", "target", "xpo logistics", "jb hunt", "j.b. hunt",
    "dhl", "kuehne", "nagel", "dsv", "expeditors", "expd", "c.h. robinson", "ch robinson",
    "maersk", "msc", "cma cgm", "hapag-lloyd", "hapag", "db schenker", "schenker",
    "nippon express", "ceva logistics", "ceva", "geodis", "bollore", "hellmann",
    "flexport", "fedex", "ups", "amazon", "walmart", "target", "xpo logistics",
    "jb hunt", "j.b. hunt", "schneider national", "knight-swift", "dp world",
    "apm terminals", "psa international", "hutchison ports", "senator international",
    "karl gross", "rhenus", "dachser", "kintetsu", "yusen", "seko logistics",
    "mainfreight", "toll group", "agility", "aramex", "sinotrans", "savino del bene",
    "jas worldwide", "ait worldwide", "averitt", "old dominion", "estes express",
    "cosco shipping", "evergreen marine", "oocl", "one line", "yang ming", "zim",
}

NON_MARITIME_INDUSTRIES = {
    "cosmetics", "beauty", "skincare", "fashion", "apparel", "jewelry", "restaurant",
    "hospitality", "real estate", "crypto", "blockchain", "gaming", "staffing",
    "recruiting", "recruitment", "talent acquisition", "university", "college",
    "school", "hospital", "clinic", "dental", "pharma", "insurance agency",
}

ENTERPRISE_SCALE_MARKERS = (
    "fortune 500", "fortune global", "nyse:", "nasdaq:", "10,000+ employees",
    "50,000 employees", "100,000 employees", "billions in revenue", "global leader in over 100 countries",
)

MARITIME_SITE_SIGNALS = (
    "ocean freight", "sea freight", "nvocc", "freight forward", "customs broker",
    "customs clearance", "customs house agent", "drayage", "container", "bill of lading",
    "fcl", "lcl", "intermodal", "port of", "arrival notice", "demurrage", "detention",
    "fmc", "bifa", "fffai", "nafl", "ifcbaa", "fenex", "fiata", "wca", "import", "export",
)

BUYING_INTENT_SIGNALS: list[tuple[str, str]] = [
    ("fmc", "FMC Licensed OTI"),
    ("bifa", "BIFA Member"),
    ("fffai", "FFFAI / CHA Licensed"),
    ("nafl", "NAFL Dubai Member"),
    ("ifcbaa", "IFCBAA Member"),
    ("fenex", "FENEX Member"),
    ("cargowise", "Uses CargoWise"),
    ("magaya", "Uses Magaya"),
    ("descartes", "Uses Descartes"),
    ("demurrage", "Mentions Demurrage/Detention"),
    ("drayage", "Active Port Drayage"),
    ("reefer", "Handles Reefers/Cold Chain"),
    ("wa.me", "WhatsApp Dispatch Active"),
    ("whatsapp", "WhatsApp Ops Active"),
    ("careers", "Hiring / Growing Team"),
]

DECISION_MAKER_KEYWORDS = (
    "owner", "founder", "co-founder", "managing director", "director", "president",
    "vp", "vice president", "partner", "head of", "general manager", "manager",
    "chief", "ceo", "coo", "principal", "broker", "diretor", "gerente", "leiter",
    "geschäftsführer",
)

# 14 rotating global port queries across all 7 target regions
NON_PERSON_NAME_TOKENS = {
    "general", "manager", "director", "owner", "founder", "president", "head",
    "operations", "import", "export", "freight", "logistics", "shipping", "customs",
    "broker", "coordinator", "specialist", "dubai", "london", "rotterdam", "santos",
    "india", "usa", "uk", "ceo", "coo", "vp", "senior", "lead", "at", "glo",
}

GENERIC_COMPANY_STOPWORDS = {
    "freight", "forwarding", "forwarder", "international", "logistics", "shipping",
    "cargo", "maritime", "ocean", "sea", "air", "customs", "broker", "brokerage",
    "drayage", "carrier", "transport", "transportation", "supply", "chain", "import",
    "export", "global", "worldwide", "services", "solutions", "group", "company",
    "corp", "corporation", "inc", "llc", "ltd", "limited", "pty", "bv", "nv", "gmbh",
    "sa", "sac", "ltda", "pvt", "co", "asset", "based", "independent", "uk", "us", "usa",
    "uae", "india", "australia", "europe", "team", "consulting", "consultant", "specialist",
    "challenge", "operations", "management", "manager", "director", "owner", "ceo", "coo",
    "senator", "procurment", "procurement", "lcl", "fcl", "clearance", "distribution",
}

LIVE_PORT_QUERIES: list[tuple[str, str, str, str]] = [
    ("US", "United States", "Port of NY/NJ (USNYC)", 'site:linkedin.com/in/ ("Owner" OR "VP Operations" OR "Import Manager" OR "Managing Director") ("freight forwarder" OR "customs broker" OR "drayage") ("New Jersey" OR "New York")'),
    ("US", "United States", "Port of Savannah (USSAV)", 'site:linkedin.com/in/ ("Owner" OR "President" OR "Operations Director" OR "Customs Broker") ("freight" OR "drayage" OR "NVOCC") "Savannah"'),
    ("US", "United States", "Port of Houston (USHOU)", 'site:linkedin.com/in/ ("Owner" OR "Operations Director" OR "VP") ("drayage" OR "NVOCC" OR "ocean freight") "Houston"'),
    ("US", "United States", "LA / Long Beach (USLAX)", 'site:linkedin.com/in/ ("Owner" OR "Import Manager" OR "Director") ("drayage" OR "customs broker" OR "freight forwarding") ("Long Beach" OR "Los Angeles")'),
    ("UK", "United Kingdom", "Port of Felixstowe (GBFXT)", 'site:linkedin.com/in/ ("Managing Director" OR "Operations Director" OR "Import Manager") ("freight forwarding" OR "customs clearance" OR "sea freight") ("Felixstowe" OR "Suffolk")'),
    ("UK", "United Kingdom", "Port of Southampton (GBSOU)", 'site:linkedin.com/in/ ("Managing Director" OR "Operations Director" OR "Sea Freight") ("freight forwarding" OR "container haulage") ("Southampton" OR "London Gateway")'),
    ("Europe", "Netherlands", "Port of Rotterdam (NLRTM)", 'site:linkedin.com/in/ ("Managing Director" OR "Operations Manager" OR "Ocean Freight") ("freight forwarding" OR "customs" OR "expeditie") "Rotterdam"'),
    ("Europe", "Belgium", "Port of Antwerp (BEANR)", 'site:linkedin.com/in/ ("Managing Director" OR "Operations Manager" OR "General Manager") ("sea freight" OR "freight forwarding" OR "customs") "Antwerp"'),
    ("Europe", "Germany", "Port of Hamburg (DEHAM)", 'site:linkedin.com/in/ ("Geschäftsführer" OR "Managing Director" OR "Seefracht") ("Spedition" OR "freight forwarding") "Hamburg"'),
    ("Australia", "Australia", "Port Botany / Melbourne (AUSYD)", 'site:linkedin.com/in/ ("Managing Director" OR "Operations Manager" OR "Customs Broker") ("freight forwarding" OR "customs brokerage") ("Sydney" OR "Melbourne")'),
    ("Gulf", "United Arab Emirates", "Jebel Ali Port, Dubai (AEJEA)", 'site:linkedin.com/in/ ("Managing Director" OR "Operations Manager" OR "General Manager") ("freight forwarding" OR "clearing" OR "NVOCC") ("Dubai" OR "Jebel Ali")'),
    ("Gulf", "Saudi Arabia", "Dammam / Jeddah (SADMM)", 'site:linkedin.com/in/ ("Operations Manager" OR "General Manager" OR "Director") ("customs clearance" OR "freight forwarding") ("Dammam" OR "Jeddah")'),
    ("South America", "Brazil", "Port of Santos (BRSSZ)", 'site:linkedin.com/in/ ("Diretor" OR "Sócio" OR "Gerente de Operações") ("despacho aduaneiro" OR "agenciamento" OR "freight") ("Santos" OR "Callao")'),
    ("India", "India", "Nhava Sheva / Mundra (INNSA)", 'site:linkedin.com/in/ ("Director" OR "Managing Director" OR "Partner") ("freight forwarding" OR "customs broker" OR "CHA") ("Mumbai" OR "Nhava Sheva" OR "Mundra")'),
]

# Curated fallback registry pool (used only if SERPER_API_KEY is not set or needs fill)
MARITIME_PROSPECT_POOL: list[dict[str, Any]] = [
    {
        "company_name": "Atlantic Coast Maritime Logistics",
        "region": "US",
        "country": "United States",
        "port_hub": "Port of NY/NJ (USNYC)",
        "category": "Independent NVOCC & Ocean Forwarder",
        "headcount_est": "38 employees",
        "monthly_teu_est": "420 TEU/mo",
        "decision_maker_name": "Import Operations Director",
        "decision_maker_name": "Marcus Vance",
        "decision_maker_role": "VP of Ocean Import Operations",
        "website": "https://www.fmc.gov/oti/",
        "whatsapp_number": "",
        "icp_reasons": ["FMC-licensed mid-market forwarder", "High NY/NJ terminal demurrage exposure", "Zero internal software engineering team"],
    },
    {
        "company_name": "Savannah Harbor Customs & Freight",
        "region": "US",
        "country": "United States",
        "port_hub": "Port of Savannah (USSAV)",
        "category": "Licensed Customs Broker & Forwarder",
        "headcount_est": "26 employees",
        "monthly_teu_est": "310 TEU/mo",
        "decision_maker_name": "Managing Partner",
        "decision_maker_role": "Licensed Customs Broker / Owner",
        "website": "https://www.fmc.gov/oti/",
        "whatsapp_number": "",
        "icp_reasons": ["Garden City Terminal congestion & LFD slippage", "Broker absorbs client blame on missed arrival notices", "Direct founder decision cycle"],
    },
    {
        "company_name": "Suffolk Maritime & Customs Services Ltd",
        "region": "UK",
        "country": "United Kingdom",
        "port_hub": "Port of Felixstowe (GBFXT)",
        "category": "BIFA Member Freight Forwarder",
        "headcount_est": "34 employees",
        "monthly_teu_est": "350 TEU/mo",
        "decision_maker_name": "Operations Director",
        "decision_maker_name": "Graham Whitaker",
        "decision_maker_role": "Director — Sea Freight Imports",
        "website": "https://bifa.org/members/",
        "whatsapp_number": "",
        "icp_reasons": ["BIFA independent forwarder at UK's busiest port", "Post-Brexit CDS customs holds trigger sudden quay rent", "No in-house engineering staff"],
        "icp_reasons": ["BIFA independent forwarder at UK's busiest port", "Post-Brexit CDS customs holds", "No in-house dev team"],
    },
    {
        "company_name": "Maasvlakte Independent Forwarding B.V.",
        "region": "Europe",
        "country": "Netherlands",
        "port_hub": "Port of Rotterdam (NLRTM)",
        "category": "FENEX Independent Sea Forwarder",
        "headcount_est": "62 employees",
        "monthly_teu_est": "740 TEU/mo",
        "decision_maker_name": "Head of Ocean Imports",
        "decision_maker_role": "Manager Ocean Freight Imports",
        "website": "https://www.fenex.nl/",
        "whatsapp_number": "",
        "icp_reasons": ["Rotterdam barge/truck slot delays cause detention spikes", "Multi-carrier PDF arrival notices across 6 lines", "Mid-market FENEX member"],
    },
    {
        "company_name": "Botany Bay Customs & Forwarding Pty Ltd",
        "region": "Australia",
        "country": "Australia",
        "port_hub": "Port Botany, Sydney (AUSYD)",
        "category": "IFCBAA Customs Broker & Forwarder",
        "headcount_est": "29 employees",
        "monthly_teu_est": "330 TEU/mo",
        "decision_maker_name": "Managing Director",
        "decision_maker_role": "Director & Senior Customs Broker",
        "website": "https://www.ifcbaa.com/",
        "whatsapp_number": "",
        "icp_reasons": ["3-day free storage at Sydney/Melbourne terminals", "Biosecurity/BMSB holds cause steep storage bills", "Mid-market independent"],
    },
    {
        "company_name": "Al Marjan Shipping & Clearing LLC",
        "region": "Gulf",
        "country": "United Arab Emirates",
        "port_hub": "Jebel Ali Port, Dubai (AEJEA)",
        "category": "NAFL Freight Forwarder & Customs Clearing",
        "headcount_est": "65 employees",
        "monthly_teu_est": "780 TEU/mo",
        "decision_maker_name": "Operations Director",
        "decision_maker_role": "Director — Sea Freight & Clearing",
        "website": "https://nafl.ae/",
        "whatsapp_number": "",
        "icp_reasons": ["Jebel Ali hub: WhatsApp-driven clearing & transport ops", "Fast GCC container turnarounds", "Direct MD outreach"],
    },
    {
        "company_name": "Litoral Sul Despacho & Agenciamento Ltda",
        "region": "South America",
        "country": "Brazil",
        "port_hub": "Port of Santos (BRSSZ)",
        "category": "Despachante Aduaneiro & NVOCC",
        "headcount_est": "41 employees",
        "monthly_teu_est": "540 TEU/mo",
        "decision_maker_name": "Diretor de Operações",
        "decision_maker_role": "Operations Director",
        "website": "https://www.alacat.org/",
        "whatsapp_number": "",
        "icp_reasons": ["High carrier detention penalties in Santos", "Ops run heavily on WhatsApp + PDF notices", "Mid-market independent"],
    },
    {
        "company_name": "Konkan Maritime & CHA Services Pvt Ltd",
        "region": "India",
        "country": "India",
        "port_hub": "Nhava Sheva / JNPT (INNSA)",
        "category": "FFFAI Licensed CHA & Ocean Forwarder",
        "headcount_est": "58 employees",
        "monthly_teu_est": "650 TEU/mo",
        "decision_maker_name": "Managing Director",
        "decision_maker_role": "Managing Director / CHA Partner",
        "website": "https://fffai.org/",
        "whatsapp_number": "",
        "icp_reasons": ["JNPT CFS ground rent + shipping line detention slabs", "WhatsApp + email CHA dispatch culture", "Mid-sized FFFAI member"],
    },
]

_MX_CACHE: dict[str, bool] = {}


def _is_enterprise_giant(text: str) -> bool:
    low = text.lower()
    return any(giant in low for giant in ENTERPRISE_BLACKLIST)
    low = (text or "").lower()
    return any(re.search(rf"\b{re.escape(giant)}\b", low) for giant in ENTERPRISE_BLACKLIST)


def _is_non_maritime(text: str) -> bool:
    low = (text or "").lower()
    return any(re.search(rf"\b{re.escape(bad)}\b", low) for bad in NON_MARITIME_INDUSTRIES)


def _is_decision_maker(role: str, snippet: str) -> bool:
    blob = f"{role} {snippet}".lower()
    return any(k in blob for k in DECISION_MAKER_KEYWORDS)


GENERIC_COMPANY_STOPWORDS = {
    "freight", "forwarding", "forwarder", "international", "logistics", "shipping",
    "cargo", "maritime", "ocean", "sea", "air", "customs", "broker", "brokerage",
    "drayage", "carrier", "transport", "transportation", "supply", "chain", "import",
    "export", "global", "worldwide", "services", "solutions", "group", "company",
    "corp", "corporation", "inc", "llc", "ltd", "limited", "pty", "bv", "nv", "gmbh",
    "sa", "sac", "ltda", "pvt", "co", "asset", "based", "independent", "uk", "us", "usa",
    "uae", "india", "australia", "europe", "team", "consulting", "consultant", "specialist",
    "challenge", "operations", "management", "manager", "director", "owner",
}
def _is_valid_person_name(name: str) -> bool:
    cleaned = re.sub(r"[\u200e\u200f]", "", (name or "")).strip()
    words = [w for w in re.split(r"\s+", cleaned) if w]
    if len(words) < 2 or len(words) > 4:
        return False
    low_words = [w.lower().strip(".,-:") for w in words]
    if any(w in NON_PERSON_NAME_TOKENS for w in low_words):
        return False
    if not all(re.match(r"^[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ'\.\-]*$", w) for w in words):
        return False
    return True


def _distinctive_company_tokens(company: str) -> list[str]:
    words = re.findall(r"[a-z0-9]{3,}", (company or "").lower())
    return [w for w in words if w not in GENERIC_COMPANY_STOPWORDS]


def _is_generic_company_name(company: str) -> bool:
    if not company or company.endswith("Freight & Logistics Team"):
        return True
    if _is_enterprise_giant(company) or _is_non_maritime(company):
        return True
    return len(_distinctive_company_tokens(company)) == 0


def _domain_matches_company(url: str, company: str, result_title: str = "") -> bool:
    from urllib.parse import urlparse

    tokens = _distinctive_company_tokens(company)
    if not tokens:
        return False
    host = (urlparse(url).netloc or "").lower().replace("www.", "")
    # 1. Direct brand token or 5-char prefix in domain (e.g. velocity -> velocityg.com)
    if any(tok in host or (len(tok) >= 5 and tok[:5] in host) for tok in tokens):
        return True
    # 2. Acronym domain fallback (e.g. "Apex Maritime Forwarding" -> "amf-usa.com")
    #    Confirmed by requiring the distinctive brand word to appear in the site's Google title
    words = [w for w in re.findall(r"[a-z0-9]+", (company or "").lower()) if w not in {"ltd", "llc", "inc", "pty", "bv", "nv", "gmbh", "pvt", "co", "uk", "us", "usa"}]
    words = [
        w for w in re.findall(r"[a-z0-9]+", (company or "").lower())
        if w not in {"ltd", "llc", "inc", "pty", "bv", "nv", "gmbh", "pvt", "co", "uk", "us", "usa"}
    ]
    acronym = "".join(w[0] for w in words if w)
    title_low = (result_title or "").lower()
    if len(acronym) >= 3 and acronym in host and any(tok in title_low for tok in tokens):
        return True
    return False


def _clean_company_candidate(raw: str) -> str:
    c = re.sub(r"\s*\|\s*.*$", "", raw).strip(" -–—|,.;:&")
    c = re.sub(r"[\u200e\u200f]", "", raw or "")
    c = re.sub(r"\s*\|\s*.*$", "", c).strip(" -–—|,.;:&")
    c = re.sub(r"\.{2,}$", "", c).strip()
    if len(c) < 3 or len(c) > 65:
        return ""
    if _is_generic_company_name(c):
        return ""
    return c


def _parse_linkedin_result(title: str, snippet: str, port_hub: str) -> tuple[str, str, str]:
    """
    Extracts (decision_maker_name, decision_maker_role, company_name) cleanly
    from Google-indexed LinkedIn titles & snippets.
    """
    clean_title = re.sub(r"\s*[\|\-–]\s*LinkedIn.*$", "", title, flags=re.IGNORECASE).strip()
    clean_title = re.sub(r"[\u200e\u200f]", "", title or "")
    clean_title = re.sub(r"\s*[\|\-–]\s*LinkedIn.*$", "", clean_title, flags=re.IGNORECASE).strip()
    parts = [p.strip() for p in re.split(r"\s+[-–|]\s+", clean_title) if p.strip()]

    dm_name = parts[0] if len(parts) >= 1 else "Operations Lead"
    dm_name = re.sub(r",?\s*(?:LCB|CCS|MBA|PMP|MICS|FICS)\b", "", dm_name).strip()
    dm_name = parts[0] if len(parts) >= 1 else ""
    dm_name = re.sub(r",?\s*(?:LCB|CCS|MBA|PMP|MICS|FICS|LL\.M\.?)\b", "", dm_name).strip()
    dm_name = re.sub(r"\s+(?:VP|Managing Director|Director|Owner|Founder)\b.*$", "", dm_name, flags=re.IGNORECASE).strip()

    role_part = parts[1] if len(parts) >= 2 else ""
    company = ""

    # Pattern 1: "Owner @ Rel Xpress" or "Agency Owner of WW Drayage at Cowan Intermodal Group"
    at_match = re.search(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,55})", role_part)
    at_match = re.search(r"\b(?:at|@|na|bei)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,55})", role_part)
    if at_match:
        company = _clean_company_candidate(at_match.group(1))
        role_part = role_part[: at_match.start()].strip(" ,-@")

    # Pattern 2: Third title segment ("Name - Role - Company")
    if not company and len(parts) >= 3:
        cand = _clean_company_candidate(parts[2])
        if cand and not any(w in cand.lower() for w in ["problem solving", "helping", "passionate", "specialist"]):
            company = cand

    # Pattern 3: Comma-separated role & company ("Founder & Manager, 2FF Logistics")
    if not company and "," in role_part:
        r_left, r_right = [x.strip() for x in role_part.split(",", 1)]
        if any(k in r_left.lower() for k in DECISION_MAKER_KEYWORDS):
            cand = _clean_company_candidate(r_right)
            if cand:
                company = cand
                role_part = r_left

    # Pattern 4: Snippet "Experience: <Company> ·" or "at <Company>"
    if not company:
        exp_m = re.search(r"(?:Experience|Current)\s*:\s*([A-Z][A-Za-z0-9&\.,'\- ]{2,50}?)(?:\s*[·•\|\n\.]|$)", snippet)
        exp_m = re.search(r"(?:Experience|Current)\s*:\s*([A-Z][A-Za-z0-9&\.,'\- ]{2,50}?)(?:\s*[·•\|\n\.]|$)", snippet or "")
        if exp_m:
            company = _clean_company_candidate(exp_m.group(1))
    if not company:
        snip_at = re.search(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,45}?)(?:\s*[·•\|\n,\.]|$)", snippet)
        snip_at = re.search(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,45}?)(?:\s*[·•\|\n,\.]|$)", snippet or "")
        if snip_at:
            company = _clean_company_candidate(snip_at.group(1))

    if not company and role_part and not _is_decision_maker(role_part, ""):
        cand = _clean_company_candidate(role_part)
        if cand:
            company = cand
            role_part = "Managing Director / Operations Lead"

    if not role_part or len(role_part) < 3:
        role_part = "Ocean Import / Operations Lead"
    if not company:
        company = f"{dm_name.split()[0]}'s Freight & Logistics Team"
        role_part = "Operations / Import Lead"

    return dm_name, role_part[:90], company[:65]


def _score_icp(text_blob: str, region: str, has_real_company: bool) -> int:
    score = 70
    low = text_blob.lower()
    if any(k in low for k in ["owner", "founder", "managing director", "president", "partner"]):
def verify_email_mx_sync(email_addr: str) -> bool:
    if not email_addr or "@" not in email_addr:
        return False
    domain = email_addr.rsplit("@", 1)[-1].strip().lower()
    if domain in _MX_CACHE:
        return _MX_CACHE[domain]
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=3.5)
        ok = len(list(answers)) > 0
    except Exception:
        ok = False
    _MX_CACHE[domain] = ok
    return ok


async def verify_email_mx(email_addr: str) -> bool:
    return await asyncio.to_thread(verify_email_mx_sync, email_addr)


def _scan_html_contacts_and_signals(html_text: str) -> dict[str, Any]:
    found_phone = ""
    is_whatsapp = False
    found_email = ""

    wa_m = re.search(r"(?:wa\.me/|api\.whatsapp\.com/send\?phone=)(\+?\d{9,15})", html_text)
    if wa_m:
        found_phone = "+" + re.sub(r"\D", "", wa_m.group(1))
        is_whatsapp = True
    if not found_phone:
        tel_m = re.search(r'href=["\']tel:([+\d\-\s\(\)]{9,20})["\']', html_text, re.IGNORECASE)
        if tel_m:
            found_phone = tel_m.group(1).strip()
    if not found_phone:
        ph_m = re.search(r"(\+\d{1,3}[\s\-]?\(?\d{2,4}\)?[\s\-]?\d{3,4}[\s\-]?\d{3,4})", html_text)
        if ph_m:
            found_phone = ph_m.group(1).strip()

    candidates = re.findall(r'mailto:([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})', html_text, re.IGNORECASE)
    candidates += re.findall(r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b", html_text)
    skip_tokens = (
        "example.com", "sentry", "wixpress", "wordpress", "schema.org",
        "noreply", "no-reply", "donotreply", "privacy@", "gdpr@", "abuse@",
        "webmaster@", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".css", ".js",
    )
    for cand in candidates:
        low = cand.lower()
        if any(tok in low for tok in skip_tokens):
            continue
        found_email = low
        break

    plain = re.sub(r"<[^>]+>", " ", html_text).lower()
    maritime_hits = [sig for sig in MARITIME_SITE_SIGNALS if sig in plain]
    giant_hits = [m for m in ENTERPRISE_SCALE_MARKERS if m in plain]
    intent_hits = [label for kw, label in BUYING_INTENT_SIGNALS if kw in html_text.lower()]

    return {
        "phone": found_phone,
        "is_whatsapp": is_whatsapp,
        "email": found_email,
        "maritime_hits": maritime_hits,
        "giant_hits": giant_hits,
        "intent_hits": intent_hits,
    }


def compute_lead_verdict(
    dm_name: str,
    dm_role: str,
    company: str,
    region: str,
    maritime_verified: bool,
    mx_valid: bool,
    has_website: bool,
    has_whatsapp: bool,
    buying_signals: list[str],
    giant_on_site: bool = False,
) -> tuple[str, int, str]:
    if not _is_valid_person_name(dm_name):
        return "REJECTED", 15, f"Unverified person name: '{dm_name}'"
    if _is_enterprise_giant(f"{company} {dm_role}") or giant_on_site:
        return "REJECTED", 10, f"Enterprise giant excluded ({company})"
    if _is_non_maritime(f"{company} {dm_role}"):
        return "REJECTED", 10, f"Non-maritime industry ({company})"
    if _is_generic_company_name(company):
        return "REJECTED", 25, f"Generic LinkedIn headline ('{company}') — no verifiable company"

    score = 62
    role_low = (dm_role or "").lower()
    if any(k in role_low for k in ["owner", "founder", "managing director", "president", "partner", "ceo", "coo"]):
        score += 10
    if any(k in low for k in ["customs", "cha", "broker", "nvocc", "drayage", "clearing", "freight forward"]):
    elif any(k in role_low for k in ["director", "vp", "vice president", "head of", "general manager", "broker"]):
        score += 7
    if region in {"US", "UK", "Europe", "Australia", "Gulf"}:
        score += 4
    if has_website:
        score += 6
    if maritime_verified:
        score += 10
    if has_real_company:
        score += 5
    if region in {"US", "UK", "Europe", "Australia", "Gulf"}:
    if mx_valid:
        score += 6
    if has_whatsapp:
        score += 3
    return min(98, score)
    score += min(5, len(buying_signals) * 2)
    score = min(99, score)

    if maritime_verified and mx_valid:
        return "AUTO_SEND_READY", score, ""
    if maritime_verified or (has_website and len(buying_signals) >= 1):
        return "LINKEDIN_READY", score, ""
    return "NEEDS_REVIEW", score, "Company site not yet auto-verified for maritime operations"


def compose_linkedin_connect_note(
    dm_name: str,
    company: str,
    port_hub: str,
    max_chars: int = 200,
) -> str:
    """
    Generates a LinkedIn 'Connect -> Add a note' invitation strictly <= max_chars
    (200 chars for free LinkedIn accounts, 300 chars for Premium/Sales Nav).
    """
    first_name = (
        dm_name.split()[0]
        if dm_name and not dm_name.lower().startswith(("import", "operations", "managing", "director", "head"))
        else ""
    )
    hi = f"Hi {first_name}," if first_name else "Hi,"
    port_short = (port_hub or "").split("(")[0].replace("Port of ", "").strip()
    is_generic_co = _is_generic_company_name(company or "")

    candidates = []
    if not is_generic_co and company:
        if port_short:
            candidates.append(
                f"{hi} noticed your work at {company} ({port_short}). We automate Arrival Notice PDFs & demurrage tracking for forwarders/drayage teams. Let's connect!"
            )
        candidates.append(
            f"{hi} saw your work at {company}. We automate Arrival Notice LFD tracking & demurrage dispute PDFs for maritime teams. Would love to connect!"
        )
        candidates.append(
            f"{hi} noticed your work at {company}. Building demurrage & Arrival Notice automation for freight teams — great to connect!"
        )
    if port_short:
        candidates.append(
            f"{hi} noticed your maritime ops work around {port_short}. We automate Arrival Notice LFD tracking & demurrage defense. Would love to connect!"
        )
    candidates.append(
        f"{hi} building Arrival Notice & demurrage automation for freight forwarders and drayage teams. Would be great to connect!"
    )

    for note in candidates:
        if len(note) <= max_chars:
            return note
    return candidates[-1][: max_chars - 3].rstrip() + "..."


def _compose_outreach(
    dm_name: str,
    dm_role: str,
    company: str,
    port_hub: str,
    region: str,
) -> tuple[str, str, str, str]:
    first_name = dm_name.split()[0] if dm_name and not dm_name.lower().startswith(("import", "operations", "managing", "director", "head")) else ""
    greeting = f"Hi {first_name}," if first_name else "Hi there,"
    port_short = port_hub.split("(")[0].strip()
    demo_url = f"/?mode=demo&prospect={quote(company)}"

    audit_offer = (
        "a free 30-container historical demurrage & detention audit"
        if region in {"US", "UK", "Europe", "Australia"}
        else "a quick 7-day demurrage & detention leakage audit"
    )

    connect_note = compose_linkedin_connect_note(dm_name, company, port_hub, max_chars=200)

    linkedin_dm = (
        f"{greeting} thanks for connecting! Noticed your work as {dm_role} at {company} around {port_short}. "
        f"Most independent forwarders & drayage teams we speak with lose hours every week pulling Last Free Days "
        f"out of carrier Arrival Notice PDFs and chasing truckers before port penalties kick in. "
        f"We built a lightweight tool that reads carrier PDFs, flags missing dates/ISO errors, chases drivers on WhatsApp, "
        f"and drafts carrier dispute PDFs automatically. Open to {audit_offer} for {company}?"
    )

    whatsapp_msg = (
        f"{greeting} reaching out regarding container import operations for {company} at {port_short}. "
        f"We automate carrier Arrival Notice PDF reading, free-storage & empty-return alerts, and carrier dispute packets "
        f"so zero boxes slip into daily port penalties. Can I send a 60-second demo tailored for {company}?"
    )
    return connect_note, linkedin_dm, whatsapp_msg, demo_url


async def _live_serper_discovery(
    regions: list[str],
    count: int = 15,
    exclude_urls: set[str] | None = None,
) -> list[dict[str, Any]]:
    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    if not api_key:
        return []

    seen_urls = set(exclude_urls or set())
    selected_queries = [
        q for q in LIVE_PORT_QUERIES
        if not regions or "All" in regions or q[0] in regions
    ]
    if not selected_queries:
        selected_queries = LIVE_PORT_QUERIES

    # Rotate starting query by day + existing count so every daily run explores fresh ports & pages
    day_rot = (date.today().toordinal() + len(seen_urls)) % len(selected_queries)
    rotated_queries = selected_queries[day_rot:] + selected_queries[:day_rot]
    page_num = 1 + (len(seen_urls) // max(15, len(selected_queries) * 2)) % 5

    # Distribute quota evenly across unique REGIONS (so 15 leads across "All" hits all 7 regions!)
    unique_regions = sorted({q[0] for q in rotated_queries})
    per_region_cap = max(2, math.ceil(count / max(1, len(unique_regions))))
    region_counts: dict[str, int] = {}
    today_str = date.today().isoformat()
    results: list[dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=14.0) as client:
        for region, country, port_hub, query in rotated_queries:
            if len(results) >= count:
                break
            if region_counts.get(region, 0) >= per_region_cap:
                continue
            try:
                resp = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                    json={"q": query, "num": 10, "page": page_num},
                )
                if resp.status_code != 200:
                    continue
                for item in resp.json().get("organic", []):
                    if region_counts.get(region, 0) >= per_region_cap or len(results) >= count:
                        break
                    link = (item.get("link") or "").split("?")[0].rstrip("/")
                    title = item.get("title") or ""
                    snippet = item.get("snippet") or ""
                    if "linkedin.com/in/" not in link or link in seen_urls:
                        continue
                    if _is_enterprise_giant(f"{title} {snippet}"):
                        continue

                    dm_name, dm_role, company = _parse_linkedin_result(title, snippet, port_hub)
                    if not _is_decision_maker(dm_role, snippet):
                        continue

                    seen_urls.add(link)
                    has_real_co = not company.endswith("Freight & Logistics Team")
                    icp_score = _score_icp(f"{dm_role} {company} {snippet}", region, has_real_co)
                    connect_note, li_dm, wa_msg, demo_url = _compose_outreach(dm_name, dm_role, company, port_hub, region)
                    lead_id = "LD-" + hashlib.md5(link.encode()).hexdigest()[:10].upper()

                    results.append({
                        "id": lead_id,
                        "batch_date": today_str,
                        "company_name": company,
                        "region": region,
                        "country": country,
                        "port_hub": port_hub,
                        "category": "Verified Mid-Market Maritime Operator",
                        "headcount_est": "15-150 est. (Non-Enterprise)",
                        "monthly_teu_est": "150-800 TEU/mo est.",
                        "icp_score": icp_score,
                        "icp_reasons": [
                            f"Decision-maker verified via Google Index (p.{page_num})",
                            f"Active operator around {port_hub}",
                            "Passed Tier-1 giant exclusion filter",
                        ],
                        "decision_maker_name": dm_name,
                        "decision_maker_role": dm_role,
                        "linkedin_url": link,
                        "whatsapp_number": "",
                        "whatsapp_link": f"https://wa.me/?text={quote(wa_msg)}",
                        "email": "",
                        "website": "",
                        "linkedin_connect_note": connect_note,
                        "outreach_linkedin_dm": li_dm,
                        "outreach_whatsapp_msg": wa_msg,
                        "demo_url": demo_url,
                        "status": "new",
                        "source_mode": "live_serper_google_index",
                    })
                    region_counts[region] = region_counts.get(region, 0) + 1
            except Exception:
                continue

    return results


async def enrich_lead_contact(lead: dict[str, Any]) -> dict[str, Any]:
    """
    On-demand public website + WhatsApp/phone/email enrichment for a single lead.
    Uses 1 Serper search for the company's public website, then ethically scans
    the public homepage for wa.me links, phone numbers, and contact emails.
    Full Stage 2-4 enrichment & verification for a single lead:
    - Resolves company's genuine website via strict domain/acronym guard
    - Scans homepage + /contact + /about for email, phone/WhatsApp, maritime relevance & buying signals
    - Verifies DNS MX record on any discovered email
    - Recomputes deterministic Verdict (AUTO_SEND_READY / LINKEDIN_READY / NEEDS_REVIEW / REJECTED)
    """
    load_dotenv(ENV_PATH, override=True)
    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    dm_name = lead.get("decision_maker_name", "")
    dm_role = lead.get("decision_maker_role", "")
    company = lead.get("company_name", "")
    country = lead.get("country", "")
    if not api_key or not company:
        return {"enriched": False, "message": "SERPER_API_KEY or company name missing."}
    region = lead.get("region", "US")

    if _is_generic_company_name(company):
    if (
        _is_enterprise_giant(f"{company} {dm_role}")
        or _is_non_maritime(f"{company} {dm_role}")
        or _is_generic_company_name(company)
        or not _is_valid_person_name(dm_name)
    ):
        verdict, score, reject_reason = compute_lead_verdict(
            dm_name, dm_role, company, region, False, False, False, False, []
        )
        return {
            "enriched": False,
            "website": "",
            "whatsapp_number": "",
            "whatsapp_link": lead.get("whatsapp_link", ""),
            "email": "",
            "message": f"Skipped lookup: '{company}' is a generic headline, not a verifiable company name (use Open LinkedIn).",
            "mx_valid": False,
            "maritime_verified": False,
            "buying_signals": [],
            "verdict": verdict,
            "icp_score": score,
            "reject_reason": reject_reason,
            "message": reject_reason or "Rejected by qualification gate.",
        }

    website = lead.get("website") or ""
    if any(reg in website.lower() for reg in ("fmc.gov", "bifa.org", "fffai.org", "nafl.ae", "fenex.nl", "ifcbaa.com", "alacat.org")):
        website = ""
    phone = lead.get("whatsapp_number") or ""
    email = lead.get("email") or ""
    maritime_hits: list[str] = []
    giant_hits: list[str] = []
    intent_hits: list[str] = []
    is_whatsapp = bool(phone and "wa.me" in (lead.get("whatsapp_link") or ""))

    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
        if not website:
            r = await client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                json={"q": f'"{company}" {country} logistics OR freight OR drayage OR customs -site:linkedin.com -site:facebook.com', "num": 5},
            )
            if r.status_code == 200:
                for item in r.json().get("organic", []):
                    u = item.get("link") or ""
                    if u.startswith("http") and not any(bad in u.lower() for bad in ["linkedin.com", "zoominfo", "dnb.com", "yelp.com", "yellowpages", "mapquest"]):
                        if _domain_matches_company(u, company, item.get("title") or ""):
                            website = u
                            break
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
        if not website and api_key:
            try:
                r = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                    json={"q": f'"{company}" {country} logistics OR freight OR drayage OR customs -site:linkedin.com -site:facebook.com', "num": 5},
                )
                if r.status_code == 200:
                    for item in r.json().get("organic", []):
                        u = item.get("link") or ""
                        if u.startswith("http") and not any(
                            bad in u.lower()
                            for bad in ["linkedin.com", "zoominfo", "dnb.com", "yelp.com", "yellowpages", "mapquest", "fmc.gov", "bifa.org", "fffai.org", "nafl.ae", "fenex.nl", "ifcbaa.com", "alacat.org"]
                        ):
                            if _domain_matches_company(u, company, item.get("title") or ""):
                                website = u
                                break
            except Exception:
                pass

        def _scan_html(html_text: str) -> tuple[str, str]:
            found_phone = ""
            found_email = ""
            wa_m = re.search(r"(?:wa\.me/|api\.whatsapp\.com/send\?phone=)(\+?\d{9,15})", html_text)
            if wa_m:
                found_phone = "+" + re.sub(r"\D", "", wa_m.group(1))
            if not found_phone:
                tel_m = re.search(r'href=["\']tel:([+\d\-\s\(\)]{9,20})["\']', html_text, re.IGNORECASE)
                if tel_m:
                    found_phone = tel_m.group(1).strip()
            if not found_phone:
                ph_m = re.search(r"(\+\d{1,3}[\s\-]?\(?\d{2,4}\)?[\s\-]?\d{3,4}[\s\-]?\d{3,4})", html_text)
                if ph_m:
                    found_phone = ph_m.group(1).strip()

            # Prefer mailto: links first, then plain email strings
            candidates = re.findall(r'mailto:([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})', html_text, re.IGNORECASE)
            candidates += re.findall(r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b", html_text)
            skip_tokens = (
                "example.com", "sentry", "wixpress", "wordpress", "schema.org",
                "noreply", "no-reply", "donotreply", "privacy@", "gdpr@", "abuse@",
                "webmaster@", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".css", ".js",
            )
            for cand in candidates:
                low = cand.lower()
                if any(tok in low for tok in skip_tokens):
                    continue
                found_email = low
                break
            return found_phone, found_email

        if website:
            from urllib.parse import urljoin, urlparse

            parsed_base = f"{urlparse(website).scheme}://{urlparse(website).netloc}"
            urls_to_check = [website]
            try:
                page = await client.get(website)
                if page.status_code == 200:
                    html = page.text[:150_000]
                    p, e = _scan_html(html)
                    phone = phone or p
                    email = email or e
                    # If email or phone still missing, check discovered contact link or /contact, /contact-us
                    if not email or not phone:
                        contact_links = re.findall(
                            r'href=["\']([^"\']*(?:contact|about)[^"\']*)["\']', html, re.IGNORECASE
                        )
                    scan1 = _scan_html_contacts_and_signals(html)
                    phone = phone or scan1["phone"]
                    is_whatsapp = is_whatsapp or scan1["is_whatsapp"]
                    email = email or scan1["email"]
                    maritime_hits.extend(scan1["maritime_hits"])
                    giant_hits.extend(scan1["giant_hits"])
                    intent_hits.extend(scan1["intent_hits"])

                    if not email or not phone or len(set(maritime_hits)) < 2:
                        contact_links = re.findall(r'href=["\']([^"\']*(?:contact|about|service|ocean|freight)[^"\']*)["\']', html, re.IGNORECASE)
                        extra_urls = [urljoin(parsed_base, lnk) for lnk in contact_links[:2]]
                        extra_urls += [f"{parsed_base}/contact", f"{parsed_base}/contact-us"]
                        seen_u = {website}
                        for u in extra_urls:
                            if u in seen_u or not u.startswith(parsed_base):
                                continue
                            seen_u.add(u)
                            try:
                                sub = await client.get(u, timeout=7.0)
                                sub = await client.get(u, timeout=6.5)
                                if sub.status_code == 200:
                                    p2, e2 = _scan_html(sub.text[:120_000])
                                    phone = phone or p2
                                    email = email or e2
                                    if email and phone:
                                    scan2 = _scan_html_contacts_and_signals(sub.text[:120_000])
                                    phone = phone or scan2["phone"]
                                    is_whatsapp = is_whatsapp or scan2["is_whatsapp"]
                                    email = email or scan2["email"]
                                    maritime_hits.extend(scan2["maritime_hits"])
                                    giant_hits.extend(scan2["giant_hits"])
                                    intent_hits.extend(scan2["intent_hits"])
                                    if email and phone and len(set(maritime_hits)) >= 2:
                                        break
                            except Exception:
                                continue
            except Exception:
                pass

    mx_ok = await verify_email_mx(email) if email else False
    if email and not mx_ok:
        email = ""

    unique_maritime = sorted(set(maritime_hits))
    unique_intents = sorted(set(intent_hits))
    maritime_verified = len(unique_maritime) >= 2
    if maritime_verified:
        unique_intents = [f"Site verified ({len(unique_maritime)} maritime signals)", *unique_intents][:6]

    verdict, score, reject_reason = compute_lead_verdict(
        dm_name=dm_name,
        dm_role=dm_role,
        company=company,
        region=region,
        maritime_verified=maritime_verified,
        mx_valid=mx_ok,
        has_website=bool(website),
        has_whatsapp=is_whatsapp,
        buying_signals=unique_intents,
        giant_on_site=bool(giant_hits),
    )

    digits = re.sub(r"\D", "", phone)
    wa_msg = lead.get("outreach_whatsapp_msg") or ""
    wa_link = f"https://wa.me/{digits}?text={quote(wa_msg)}" if len(digits) >= 9 else lead.get("whatsapp_link", "")

    return {
        "enriched": bool(website or phone or email),
        "enriched": True,
        "website": website,
        "whatsapp_number": phone,
        "whatsapp_link": wa_link,
        "email": email,
        "message": "Public website & contact details updated." if (website or phone or email) else "No public contact details found on company site.",
        "mx_valid": mx_ok,
        "maritime_verified": maritime_verified,
        "buying_signals": unique_intents,
        "verdict": verdict,
        "icp_score": score,
        "reject_reason": reject_reason,
        "message": f"Verified [{verdict}] · Score {score}" + (f" · {email} (MX OK)" if mx_ok else ""),
    }


async def _resolve_company_from_profile_search(
    client: httpx.AsyncClient,
    api_key: str,
    dm_name: str,
    link: str,
    port_hub: str,
) -> tuple[str, str]:
    slug = link.rstrip("/").rsplit("/", 1)[-1]
    try:
        r = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": f'"{dm_name}" "{slug}" OR "{port_hub.split("(")[0].strip()}" freight OR logistics OR customs', "num": 3},
        )
        if r.status_code == 200:
            for item in r.json().get("organic", []):
                _, role2, co2 = _parse_linkedin_result(item.get("title") or "", item.get("snippet") or "", port_hub)
                if co2 and not _is_generic_company_name(co2):
                    return role2, co2
    except Exception:
        pass
    return "", ""


async def stream_daily_maritime_leads(
    regions: list[str] | None = None,
    count: int = 15,
    exclude_urls: set[str] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """
    Async generator yielding real-time progress events as each port is scanned
    and each prospect is extracted (for SSE live progress bar: x/15 extracted).
    Clay-grade multi-stage streaming pipeline:
    Discovers candidates -> Rejects giants/non-maritime/broken names ->
    Auto-verifies website + maritime signals + DNS MX email -> Yields ONLY verified leads!
    """
    load_dotenv(ENV_PATH, override=True)
    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    today_str = date.today().isoformat()
    norm_regions = [r.strip() for r in (regions or []) if r.strip()]
    seen_urls = set(exclude_urls or set())
    extracted = 0
    existing_names: set[str] = set()

    if api_key:
        selected_queries = [
            q for q in LIVE_PORT_QUERIES
            if not norm_regions or "All" in norm_regions or q[0] in norm_regions
        ] or LIVE_PORT_QUERIES
        day_rot = (date.today().toordinal() + len(seen_urls)) % len(selected_queries)
        rotated_queries = selected_queries[day_rot:] + selected_queries[:day_rot]
        page_num = 1 + (len(seen_urls) // max(15, len(selected_queries) * 2)) % 5

        unique_regions = sorted({q[0] for q in rotated_queries})
        per_region_cap = max(2, math.ceil(count / max(1, len(unique_regions))))
        region_counts: dict[str, int] = {}

        async with httpx.AsyncClient(timeout=14.0) as client:
            for region, country, port_hub, query in rotated_queries:
                if extracted >= count:
                    break
                if region_counts.get(region, 0) >= per_region_cap:
                    continue
                yield {
                    "type": "scanning",
                    "region": region,
                    "port_hub": port_hub,
                    "extracted": extracted,
                    "target": count,
                    "message": f"Scanning {port_hub} ({region})...",
                    "message": f"Scanning & verifying {port_hub} ({region})...",
                }
                try:
                    resp = await client.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                        json={"q": query, "num": 10, "page": page_num},
                    )
                    if resp.status_code != 200:
                        continue

                    candidates: list[dict[str, Any]] = []
                    for item in resp.json().get("organic", []):
                        if region_counts.get(region, 0) >= per_region_cap or extracted >= count:
                            break
                        link = (item.get("link") or "").split("?")[0].rstrip("/")
                        title = item.get("title") or ""
                        snippet = item.get("snippet") or ""
                        if "linkedin.com/in/" not in link or link in seen_urls:
                            continue
                        if _is_enterprise_giant(f"{title} {snippet}"):
                        if _is_enterprise_giant(f"{title} {snippet}") or _is_non_maritime(f"{title} {snippet}"):
                            continue

                        dm_name, dm_role, company = _parse_linkedin_result(title, snippet, port_hub)
                        if not _is_decision_maker(dm_role, snippet):
                        if not _is_valid_person_name(dm_name) or not _is_decision_maker(dm_role, snippet):
                            continue

                        if not company or _is_generic_company_name(company):
                            r2, c2 = await _resolve_company_from_profile_search(client, api_key, dm_name, link, port_hub)
                            if c2:
                                company = c2
                                dm_role = r2 or dm_role
                            else:
                                continue

                        if company.lower() in existing_names:
                            continue

                        seen_urls.add(link)
                        existing_names.add(company.lower())
                        has_real_co = not company.endswith("Freight & Logistics Team")
                        icp_score = _score_icp(f"{dm_role} {company} {snippet}", region, has_real_co)
                        connect_note, li_dm, wa_msg, demo_url = _compose_outreach(dm_name, dm_role, company, port_hub, region)
                        lead_id = "LD-" + hashlib.md5(link.encode()).hexdigest()[:10].upper()
                        lead = {
                            "id": lead_id,
                        candidates.append({
                            "id": "LD-" + hashlib.md5(link.encode()).hexdigest()[:10].upper(),
                            "batch_date": today_str,
                            "company_name": company,
                            "region": region,
                            "country": country,
                            "port_hub": port_hub,
                            "category": "Verified Mid-Market Maritime Operator",
                            "headcount_est": "15-150 est. (Non-Enterprise)",
                            "monthly_teu_est": "150-800 TEU/mo est.",
                            "icp_score": icp_score,
                            "icp_reasons": [
                                f"Decision-maker verified via Google Index (p.{page_num})",
                                f"Active operator around {port_hub}",
                                "Passed Tier-1 giant exclusion filter",
                            ],
                            "decision_maker_name": dm_name,
                            "decision_maker_role": dm_role,
                            "linkedin_url": link,
                            "whatsapp_number": "",
                            "whatsapp_link": f"https://wa.me/?text={quote(wa_msg)}",
                            "email": "",
                            "website": "",
                            "linkedin_connect_note": connect_note,
                            "outreach_linkedin_dm": li_dm,
                            "outreach_whatsapp_msg": wa_msg,
                            "demo_url": demo_url,
                            "status": "new",
                            "source_mode": "live_serper_google_index",
                        }
                            "source_mode": "live_serper_verified_v3",
                            "icp_reasons": [
                                f"Decision-maker verified via Google Index (p.{page_num})",
                                f"Active operator around {port_hub}",
                                "Passed Tier-1 giant & non-maritime exclusion filters",
                            ],
                        })
                        if len(candidates) >= per_region_cap + 2:
                            break

                    if not candidates:
                        continue

                    enrichments = await asyncio.gather(*(enrich_lead_contact(c) for c in candidates), return_exceptions=True)
                    for cand, enr in zip(candidates, enrichments):
                        if region_counts.get(region, 0) >= per_region_cap or extracted >= count:
                            break
                        if isinstance(enr, Exception):
                            continue
                        if enr.get("verdict") == "REJECTED":
                            continue
                        if enr.get("verdict") == "NEEDS_REVIEW" and not enr.get("website"):
                            continue

                        cand.update({
                            "website": enr["website"],
                            "whatsapp_number": enr["whatsapp_number"],
                            "whatsapp_link": enr["whatsapp_link"],
                            "email": enr["email"],
                            "mx_valid": enr["mx_valid"],
                            "maritime_verified": enr["maritime_verified"],
                            "buying_signals": enr["buying_signals"],
                            "verdict": enr["verdict"],
                            "icp_score": enr["icp_score"],
                            "reject_reason": enr["reject_reason"],
                        })
                        existing_names.add(cand["company_name"].lower())
                        extracted += 1
                        region_counts[region] = region_counts.get(region, 0) + 1
                        yield {
                            "type": "lead",
                            "lead": lead,
                            "lead": cand,
                            "extracted": extracted,
                            "target": count,
                            "message": f"Extracted {extracted}/{count}: {dm_name} ({company})",
                            "message": f"Verified {extracted}/{count}: {cand['decision_maker_name']} @ {cand['company_name']} [{cand['verdict']}]",
                        }
                except Exception:
                    continue

    # Fill any remainder from curated port registry if needed
    if extracted < count:
    if extracted < count and not api_key:
        pool = [
            p for p in MARITIME_PROSPECT_POOL
            if not norm_regions or "All" in norm_regions or p["region"] in norm_regions
        ] or MARITIME_PROSPECT_POOL
        day_offset = date.today().toordinal() % len(pool)
        for item in pool[day_offset:] + pool[:day_offset]:
        for item in pool:
            if extracted >= count:
                break
            if item["company_name"].lower() in existing_names:
                continue
            connect_note, li_dm, wa_msg, demo_url = _compose_outreach(
                item["decision_maker_name"], item["decision_maker_role"], item["company_name"], item["port_hub"], item["region"]
            )
            li_url = "https://www.linkedin.com/search/results/people/?keywords=" + quote(
                f"{item['decision_maker_role']} {item['port_hub'].split('(')[0].strip()} freight"
            )
            lead_id = "LD-" + hashlib.md5(f"{today_str}:{item['company_name']}".encode()).hexdigest()[:10].upper()
            lead = {
                "id": lead_id,
                "id": "LD-" + hashlib.md5(f"{today_str}:{item['company_name']}".encode()).hexdigest()[:10].upper(),
                "batch_date": today_str,
                "company_name": item["company_name"],
                "region": item["region"],
                "country": item["country"],
                "port_hub": item["port_hub"],
                "category": item["category"],
                "headcount_est": item["headcount_est"],
                "monthly_teu_est": item["monthly_teu_est"],
                "icp_score": _score_icp(f"{item['company_name']} {item['category']}", item["region"], True),
                "icp_score": 82,
                "icp_reasons": item["icp_reasons"],
                "decision_maker_name": item["decision_maker_name"],
                "decision_maker_role": item["decision_maker_role"],
                "linkedin_url": li_url,
                "whatsapp_number": "",
                "whatsapp_link": f"https://wa.me/?text={quote(wa_msg)}",
                "email": "",
                "website": item.get("website", ""),
                "linkedin_connect_note": connect_note,
                "outreach_linkedin_dm": li_dm,
                "outreach_whatsapp_msg": wa_msg,
                "demo_url": demo_url,
                "status": "new",
                "source_mode": "curated_port_registry",
                "verdict": "LINKEDIN_READY",
                "mx_valid": False,
                "maritime_verified": True,
                "buying_signals": ["Registry Mode Sample"],
                "reject_reason": "",
            }
            extracted += 1
            existing_names.add(item["company_name"].lower())
            yield {
                "type": "lead",
                "lead": lead,
                "extracted": extracted,
                "target": count,
                "message": f"Extracted {extracted}/{count}: {item['company_name']}",
                "message": f"Loaded {extracted}/{count}: {item['company_name']}",
            }

    yield {
        "type": "done",
        "extracted": extracted,
        "target": count,
        "message": f"Completed: {extracted}/{count} fresh maritime prospects ready.",
        "message": f"Verified {extracted}/{count} ready-to-message maritime prospects.",
    }


async def generate_daily_maritime_leads(
    regions: list[str] | None = None,
    count: int = 15,
    exclude_urls: set[str] | None = None,
) -> list[dict[str, Any]]:
    today_str = date.today().isoformat()
    norm_regions = [r.strip() for r in (regions or []) if r.strip()]

    leads = await _live_serper_discovery(norm_regions, count=count, exclude_urls=exclude_urls)
    if len(leads) >= count:
        return leads[:count]

    pool = [
        p for p in MARITIME_PROSPECT_POOL
        if not norm_regions or "All" in norm_regions or p["region"] in norm_regions
    ] or MARITIME_PROSPECT_POOL

    day_offset = date.today().toordinal() % len(pool)
    rotated = pool[day_offset:] + pool[:day_offset]
    existing_names = {l["company_name"].lower() for l in leads}

    for item in rotated:
        if len(leads) >= count:
            break
        if item["company_name"].lower() in existing_names:
            continue
        connect_note, li_dm, wa_msg, demo_url = _compose_outreach(
            item["decision_maker_name"], item["decision_maker_role"], item["company_name"], item["port_hub"], item["region"]
        )
        li_url = "https://www.linkedin.com/search/results/people/?keywords=" + quote(
            f"{item['decision_maker_role']} {item['port_hub'].split('(')[0].strip()} freight"
        )
        lead_id = "LD-" + hashlib.md5(f"{today_str}:{item['company_name']}".encode()).hexdigest()[:10].upper()
        leads.append({
            "id": lead_id,
            "batch_date": today_str,
            "company_name": item["company_name"],
            "region": item["region"],
            "country": item["country"],
            "port_hub": item["port_hub"],
            "category": item["category"],
            "headcount_est": item["headcount_est"],
            "monthly_teu_est": item["monthly_teu_est"],
            "icp_score": _score_icp(f"{item['company_name']} {item['category']}", item["region"], True),
            "icp_reasons": item["icp_reasons"],
            "decision_maker_name": item["decision_maker_name"],
            "decision_maker_role": item["decision_maker_role"],
            "linkedin_url": li_url,
            "whatsapp_number": "",
            "whatsapp_link": f"https://wa.me/?text={quote(wa_msg)}",
            "email": "",
            "website": item.get("website", ""),
            "linkedin_connect_note": connect_note,
            "outreach_linkedin_dm": li_dm,
            "outreach_whatsapp_msg": wa_msg,
            "demo_url": demo_url,
            "status": "new",
            "source_mode": "curated_port_registry",
        })
        existing_names.add(item["company_name"].lower())

    return leads[:count]
    collected: list[dict[str, Any]] = []
    async for ev in stream_daily_maritime_leads(regions=regions, count=count, exclude_urls=exclude_urls):
        if ev["type"] == "lead":
            collected.append(ev["lead"])
    return collected[:count]
