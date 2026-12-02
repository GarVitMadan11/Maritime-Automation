"""
pyTan Maritime Lead Intelligence Engine v3.5 — Gemini 3.8 Flash + Dual-Path Discovery

Why this beats Apollo/ZoomInfo/Clay for maritime B2B sales:
  1. Dual Discovery:
     - Path A (Company-First): Finds independent freight forwarders, customs brokers,
       and port drayage websites directly around major global ports -> verifies them ->
       then locates the Owner/MD/Ops Director on LinkedIn.
     - Path B (LinkedIn-First): Finds maritime decision-makers via Google's public
       index (zero LinkedIn cookies!) -> resolves their company website.
  2. Multi-Page Website & DNS MX Verification:
     - Crawls homepage + /contact + /about, extracts emails & phones/WhatsApp,
       verifies DNS MX records via `dnspython`.
  3. Gemini 3.8 Flash AI Qualification & Hyper-Personalization:
     - Evaluates LinkedIn snippet + full scraped website text to verify true mid-market
       maritime fit, rejects giants/non-maritime/generic junk, writes a concrete
       demurrage pain thesis, and crafts bespoke <=200c Connect Notes, Follow-up DMs,
       Cold Emails, and WhatsApp scripts referencing the company's actual ports & cargo.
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
from urllib.parse import quote, urljoin, urlparse

import dns.resolver
import httpx
from dotenv import load_dotenv

from backend.gemini_analyst import analyze_lead_with_gemini

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

ENTERPRISE_BLACKLIST = {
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
    "crowley", "matson", "total quality logistics", "tql", "echo global",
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

DIRECTORY_BLACKLIST = (
    "linkedin.com", "zoominfo.com", "dnb.com", "yelp.com", "yellowpages", "mapquest",
    "fmc.gov", "bifa.org", "fffai.org", "nafl.ae", "fenex.nl", "ifcbaa.com", "alacat.org",
    "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com", "wikipedia.org",
    "bloomberg.com", "crunchbase.com", "glassdoor.com", "indeed.com", "kompass.com",
    "importyeti.com", "panjiva.com", "volza.com", "zauba", "tofler", "clutch.co",
)

# Path B: LinkedIn-First rotating port queries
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

# Path A: Company-First discovery (finds real independent forwarder/drayage sites first, then locates MD/Owner)
COMPANY_FIRST_QUERIES: list[tuple[str, str, str, str]] = [
    ("US", "United States", "Port of NY/NJ (USNYC)", '"ocean freight" "customs brokerage" ("Newark" OR "Elizabeth" OR "New Jersey") -site:linkedin.com -DHL -Maersk -DSV -Expeditors -Flexport'),
    ("US", "United States", "Port of Savannah (USSAV)", '"container drayage" OR "customs broker" "Savannah" "Port" -site:linkedin.com -DHL -Maersk -JB -Schneider'),
    ("UK", "United Kingdom", "Port of Felixstowe (GBFXT)", '"sea freight" "customs clearance" "Felixstowe" "BIFA" -site:linkedin.com -DHL -Maersk -DSV -Kuehne'),
    ("Europe", "Netherlands", "Port of Rotterdam (NLRTM)", '"ocean freight" "customs clearance" "Rotterdam" "FENEX" OR "NVOCC" -site:linkedin.com -DHL -Maersk -DSV -Kuehne'),
    ("Australia", "Australia", "Port Botany / Melbourne (AUSYD)", '"customs broker" "sea freight" ("Sydney" OR "Melbourne") "IFCBAA" -site:linkedin.com -DHL -Maersk -Mainfreight -Toll'),
    ("Gulf", "United Arab Emirates", "Jebel Ali Port, Dubai (AEJEA)", '"freight forwarding" "customs clearance" "Jebel Ali" "Dubai" -site:linkedin.com -DHL -Maersk -Aramex -DP'),
    ("South America", "Brazil", "Port of Santos (BRSSZ)", '"despacho aduaneiro" "agenciamento" "Porto de Santos" -site:linkedin.com -DHL -Maersk -Kuehne'),
    ("India", "India", "Nhava Sheva / Mundra (INNSA)", '"customs house agent" OR "freight forwarder" ("Nhava Sheva" OR "JNPT" OR "Mundra") -site:linkedin.com -DHL -Maersk -DSV'),
]

MARITIME_PROSPECT_POOL: list[dict[str, Any]] = [
    {
        "company_name": "Atlantic Coast Maritime Logistics",
        "region": "US",
        "country": "United States",
        "port_hub": "Port of NY/NJ (USNYC)",
        "category": "Independent NVOCC & Ocean Forwarder",
        "headcount_est": "38 employees",
        "monthly_teu_est": "420 TEU/mo",
        "decision_maker_name": "Marcus Vance",
        "decision_maker_role": "VP of Ocean Import Operations",
        "website": "",
        "icp_reasons": ["FMC-licensed mid-market forwarder", "High NY/NJ terminal demurrage exposure", "Zero internal software engineering team"],
    },
]

_MX_CACHE: dict[str, bool] = {}


def _is_enterprise_giant(text: str) -> bool:
    low = (text or "").lower()
    return any(re.search(rf"\b{re.escape(giant)}\b", low) for giant in ENTERPRISE_BLACKLIST)


def _is_non_maritime(text: str) -> bool:
    low = (text or "").lower()
    return any(re.search(rf"\b{re.escape(bad)}\b", low) for bad in NON_MARITIME_INDUSTRIES)


def _is_decision_maker(role: str, snippet: str) -> bool:
    blob = f"{role} {snippet}".lower()
    return any(k in blob for k in DECISION_MAKER_KEYWORDS)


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
    tokens = _distinctive_company_tokens(company)
    if not tokens:
        return False
    host = (urlparse(url).netloc or "").lower().replace("www.", "")
    if any(tok in host or (len(tok) >= 5 and tok[:5] in host) for tok in tokens):
        return True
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
    c = re.sub(r"[\u200e\u200f]", "", raw or "")
    c = re.sub(r"\s*\|\s*.*$", "", c).strip(" -–—|,.;:&")
    c = re.sub(r"\.{2,}$", "", c).strip()
    if len(c) < 3 or len(c) > 65:
        return ""
    if _is_generic_company_name(c):
        return ""
    return c


def _parse_linkedin_result(title: str, snippet: str, port_hub: str) -> tuple[str, str, str]:
    clean_title = re.sub(r"[\u200e\u200f]", "", title or "")
    clean_title = re.sub(r"\s*[\|\-–]\s*LinkedIn.*$", "", clean_title, flags=re.IGNORECASE).strip()
    parts = [p.strip() for p in re.split(r"\s+[-–|]\s+", clean_title) if p.strip()]

    dm_name = parts[0] if len(parts) >= 1 else ""
    dm_name = re.sub(r",?\s*(?:LCB|CCS|MBA|PMP|MICS|FICS|LL\.M\.?)\b", "", dm_name).strip()
    dm_name = re.sub(r"\s+(?:VP|Managing Director|Director|Owner|Founder)\b.*$", "", dm_name, flags=re.IGNORECASE).strip()

    role_part = parts[1] if len(parts) >= 2 else ""
    company = ""

    at_match = re.search(r"\b(?:at|@|na|bei)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,55})", role_part)
    if at_match:
        company = _clean_company_candidate(at_match.group(1))
        role_part = role_part[: at_match.start()].strip(" ,-@")

    if not company and len(parts) >= 3:
        cand = _clean_company_candidate(parts[2])
        if cand and not any(w in cand.lower() for w in ["problem solving", "helping", "passionate", "specialist"]):
            company = cand

    if not company and "," in role_part:
        r_left, r_right = [x.strip() for x in role_part.split(",", 1)]
        if any(k in r_left.lower() for k in DECISION_MAKER_KEYWORDS):
            cand = _clean_company_candidate(r_right)
            if cand:
                company = cand
                role_part = r_left

    if not company:
        exp_m = re.search(r"(?:Experience|Current)\s*:\s*([A-Z][A-Za-z0-9&\.,'\- ]{2,50}?)(?:\s*[·•\|\n\.]|$)", snippet or "")
        if exp_m:
            company = _clean_company_candidate(exp_m.group(1))
    if not company:
        snip_at = re.search(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,45}?)(?:\s*[·•\|\n,\.]|$)", snippet or "")
        if snip_at:
            company = _clean_company_candidate(snip_at.group(1))

    if not company and role_part and not _is_decision_maker(role_part, ""):
        cand = _clean_company_candidate(role_part)
        if cand:
            company = cand
            role_part = "Managing Director / Operations Lead"

    if not role_part or len(role_part) < 3:
        role_part = "Operations / Import Lead"

    return dm_name, role_part[:90], company[:65]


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


def _html_to_clean_text(html_text: str) -> str:
    no_script = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", html_text, flags=re.DOTALL | re.IGNORECASE)
    plain = re.sub(r"<[^>]+>", " ", no_script)
    return re.sub(r"\s+", " ", plain).strip()


EMAIL_SKIP_TOKENS = (
    "example.com", "sentry", "wixpress", "wordpress", "schema.org",
    "noreply", "no-reply", "donotreply", "privacy@", "gdpr@", "abuse@",
    "webmaster@", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".css", ".js",
)


def _pick_best_email(candidates: list[str], domain_hint: str = "") -> str:
    """Filter junk/asset emails and prioritize company-domain or ops/import addresses."""
    valid: list[str] = []
    for cand in candidates:
        low = cand.lower().strip()
        if "@" not in low or any(tok in low for tok in EMAIL_SKIP_TOKENS):
            continue
        if domain_hint and domain_hint not in low.split("@", 1)[1]:
            continue
        if low not in valid:
            valid.append(low)
    if not valid and domain_hint:
        return _pick_best_email(candidates, domain_hint="")
    if not valid:
        return ""
    return next(
        (e for e in valid if any(k in e.split("@")[0] for k in ("import", "ops", "ocean", "sea", "freight", "customs", "dispatch"))),
        valid[0],
    )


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
    found_email = _pick_best_email(candidates)

    plain_text = _html_to_clean_text(html_text)
    plain_low = plain_text.lower()
    maritime_hits = [sig for sig in MARITIME_SITE_SIGNALS if sig in plain_low]
    giant_hits = [m for m in ENTERPRISE_SCALE_MARKERS if m in plain_low]
    intent_hits = [label for kw, label in BUYING_INTENT_SIGNALS if kw in html_text.lower()]

    return {
        "phone": found_phone,
        "is_whatsapp": is_whatsapp,
        "email": found_email,
        "maritime_hits": maritime_hits,
        "giant_hits": giant_hits,
        "intent_hits": intent_hits,
        "plain_text": plain_text[:3500],
    }


def compose_linkedin_connect_note(
    dm_name: str,
    company: str,
    port_hub: str,
    max_chars: int = 200,
) -> str:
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
) -> tuple[str, str, str, str, str, str]:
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
        f"Most independent forwarders & drayage teams we speak with lose hours pulling Last Free Days "
        f"out of carrier Arrival Notice PDFs and chasing truckers before port penalties kick in. "
        f"We built pyTan Maritime to automate carrier PDFs, track demurrage/detention, and draft dispute dossiers. "
        f"Open to {audit_offer} for {company}?"
    )

    whatsapp_msg = (
        f"{greeting} reaching out regarding container import operations for {company} at {port_short}. "
        f"We automate carrier Arrival Notice PDF reading, free-storage & empty-return alerts, and carrier dispute packets "
        f"so zero boxes slip into daily port penalties. Can I send a 60-second demo tailored for {company}?"
    )

    email_subj = f"Quick question about {port_short} arrival notices — {company}"
    email_body = (
        f"{greeting}\n\n"
        f"I noticed you oversee operations at {company} around {port_short}.\n\n"
        f"Most independent forwarders and drayage teams still spend hours pulling Last Free Days out of carrier Arrival Notice PDFs "
        f"and chasing drivers before daily port penalties kick in.\n\n"
        f"We built pyTan Maritime to automate carrier PDFs, track demurrage & empty-return clocks, and generate ready-to-send carrier dispute PDFs.\n\n"
        f"Would you be open to {audit_offer} for {company}?\n\n"
        f"Best,\nGarvit\npyTan Maritime\n\n---\n"
        f"If this isn't relevant to {company}, just reply 'stop' and I won't follow up."
    )
    return connect_note, linkedin_dm, whatsapp_msg, email_subj, email_body, demo_url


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
) -> tuple[str, int, str, str]:
    if not _is_valid_person_name(dm_name):
        return "REJECTED", 15, f"Unverified person name: '{dm_name}'", "DO_NOT_MESSAGE"
    if _is_enterprise_giant(f"{company} {dm_role}") or giant_on_site:
        return "REJECTED", 10, f"Enterprise giant excluded ({company})", "DO_NOT_MESSAGE"
    if _is_non_maritime(f"{company} {dm_role}"):
        return "REJECTED", 10, f"Non-maritime industry ({company})", "DO_NOT_MESSAGE"
    if _is_generic_company_name(company):
        return "REJECTED", 25, f"Generic LinkedIn headline ('{company}') — no verifiable company", "DO_NOT_MESSAGE"

    score = 62
    role_low = (dm_role or "").lower()
    if any(k in role_low for k in ["owner", "founder", "managing director", "president", "partner", "ceo", "coo"]):
        score += 10
    elif any(k in role_low for k in ["director", "vp", "vice president", "head of", "general manager", "broker"]):
        score += 7
    if region in {"US", "UK", "Europe", "Australia", "Gulf"}:
        score += 4
    if has_website:
        score += 6
    if maritime_verified:
        score += 10
    if mx_valid:
        score += 6
    if has_whatsapp:
        score += 3
    score += min(5, len(buying_signals) * 2)
    score = min(99, score)

    if maritime_verified and mx_valid:
        return "AUTO_SEND_READY", score, "", "EMAIL_AND_LINKEDIN"
    if maritime_verified and has_whatsapp:
        return "LINKEDIN_READY", score, "", "WHATSAPP_AND_LINKEDIN"
    if maritime_verified or (has_website and len(buying_signals) >= 1):
        return "LINKEDIN_READY", score, "", "LINKEDIN_FIRST"
    return "NEEDS_REVIEW", score, "Company site not yet auto-verified for maritime operations", "LINKEDIN_FIRST"


async def enrich_lead_contact(lead: dict[str, Any], use_gemini: bool = True) -> dict[str, Any]:
    """
    Full Clay-grade enrichment + Gemini 3.8 Flash AI Qualification for a single lead.
    """
    load_dotenv(ENV_PATH, override=True)
    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    dm_name = lead.get("decision_maker_name", "")
    dm_role = lead.get("decision_maker_role", "")
    company = lead.get("company_name", "")
    country = lead.get("country", "")
    region = lead.get("region", "US")
    port_hub = lead.get("port_hub", "")
    snippet = " | ".join(lead.get("icp_reasons") or [])

    if (
        _is_enterprise_giant(f"{company} {dm_role}")
        or _is_non_maritime(f"{company} {dm_role}")
        or _is_generic_company_name(company)
        or not _is_valid_person_name(dm_name)
    ):
        verdict, score, reject_reason, channel = compute_lead_verdict(
            dm_name, dm_role, company, region, False, False, False, False, []
        )
        return {
            "enriched": True,
            "decision_maker_name": dm_name,
            "decision_maker_role": dm_role,
            "company_name": company,
            "website": "",
            "whatsapp_number": "",
            "whatsapp_link": lead.get("whatsapp_link", ""),
            "email": "",
            "mx_valid": False,
            "maritime_verified": False,
            "buying_signals": [],
            "verdict": verdict,
            "icp_score": score,
            "reject_reason": reject_reason,
            "operator_type": "Rejected",
            "estimated_size": "",
            "pain_thesis": "",
            "recommended_channel": channel,
            "ai_verified": False,
            "linkedin_connect_note": lead.get("linkedin_connect_note", ""),
            "outreach_linkedin_dm": lead.get("outreach_linkedin_dm", ""),
            "outreach_whatsapp_msg": lead.get("outreach_whatsapp_msg", ""),
            "cold_email_subject": lead.get("cold_email_subject", ""),
            "cold_email_body": lead.get("cold_email_body", ""),
            "message": reject_reason or "Rejected by qualification gate.",
        }

    website = lead.get("website") or ""
    if any(reg in website.lower() for reg in DIRECTORY_BLACKLIST):
        website = ""
    phone = lead.get("whatsapp_number") or ""
    email = lead.get("email") or ""
    maritime_hits: list[str] = []
    giant_hits: list[str] = []
    intent_hits: list[str] = []
    site_texts: list[str] = []
    is_whatsapp = bool(phone and "wa.me" in (lead.get("whatsapp_link") or ""))

    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
        if not website and api_key:
            clean_co = re.sub(
                r"\b(?:ltd|limited|inc|incorporated|llc|plc|bv|bvba|nv|gmbh|pty|pvt|fze|fzc|co|corp|corporation)\b\.?",
                "",
                company,
                flags=re.IGNORECASE,
            ).strip(" ,.-") or company
            try:
                r = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                    json={"q": f'{clean_co} {country} (freight OR logistics OR customs OR drayage OR shipping) -site:linkedin.com -site:facebook.com', "num": 5},
                )
                if r.status_code == 200:
                    for item in r.json().get("organic", []):
                        u = item.get("link") or ""
                        if u.startswith("http") and not any(bad in u.lower() for bad in DIRECTORY_BLACKLIST):
                            if _domain_matches_company(u, company, item.get("title") or ""):
                                website = u
                                break
            except Exception:
                pass

        if website:
            parsed_base = f"{urlparse(website).scheme}://{urlparse(website).netloc}"
            try:
                page = await client.get(website)
                if page.status_code == 200:
                    html = page.text[:150_000]
                    scan1 = _scan_html_contacts_and_signals(html)
                    phone = phone or scan1["phone"]
                    is_whatsapp = is_whatsapp or scan1["is_whatsapp"]
                    email = email or scan1["email"]
                    maritime_hits.extend(scan1["maritime_hits"])
                    giant_hits.extend(scan1["giant_hits"])
                    intent_hits.extend(scan1["intent_hits"])
                    site_texts.append(scan1["plain_text"])

                    contact_links = re.findall(r'href=["\']([^"\']*(?:contact|about|service|ocean|freight)[^"\']*)["\']', html, re.IGNORECASE)
                    extra_urls = [urljoin(parsed_base, lnk) for lnk in contact_links[:2]]
                    extra_urls += [f"{parsed_base}/contact", f"{parsed_base}/contact-us"]
                    seen_u = {website}
                    for u in extra_urls:
                        if u in seen_u or not u.startswith(parsed_base):
                            continue
                        seen_u.add(u)
                        try:
                            sub = await client.get(u, timeout=6.5)
                            if sub.status_code == 200:
                                scan2 = _scan_html_contacts_and_signals(sub.text[:120_000])
                                phone = phone or scan2["phone"]
                                is_whatsapp = is_whatsapp or scan2["is_whatsapp"]
                                email = email or scan2["email"]
                                maritime_hits.extend(scan2["maritime_hits"])
                                giant_hits.extend(scan2["giant_hits"])
                                intent_hits.extend(scan2["intent_hits"])
                                site_texts.append(scan2["plain_text"])
                                if email and phone and len(site_texts) >= 2:
                                    break
                        except Exception:
                            continue
            except Exception:
                pass

        # Fallback: Serper Google-indexed domain email lookup when HTML crawl misses obfuscated emails
        if website and not email and api_key:
            host = (urlparse(website).netloc or "").lower().removeprefix("www.")
            if host and "." in host:
                try:
                    er = await client.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                        json={"q": f'site:{host} "@{host}" OR email OR contact', "num": 5},
                    )
                    if er.status_code == 200:
                        raw_blob = " ".join(
                            f"{it.get('title', '')} {it.get('snippet', '')}"
                            for it in er.json().get("organic", [])
                        )
                        found_cands = re.findall(r"\b([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\b", raw_blob)
                        email = _pick_best_email(found_cands, domain_hint=host)
                except Exception:
                    pass

    mx_ok = await verify_email_mx(email) if email else False
    if email and not mx_ok:
        email = ""

    unique_maritime = sorted(set(maritime_hits))
    unique_intents = sorted(set(intent_hits))
    maritime_verified = len(unique_maritime) >= 2
    combined_site_text = "\n\n".join(site_texts)

    # Defaults from deterministic engine
    connect_note, li_dm, wa_msg, email_subj, email_body, _ = _compose_outreach(dm_name, dm_role, company, port_hub, region)
    verdict, score, reject_reason, channel = compute_lead_verdict(
        dm_name, dm_role, company, region,
        maritime_verified, mx_ok, bool(website), is_whatsapp, unique_intents, bool(giant_hits)
    )
    operator_type = lead.get("operator_type") or "Mid-Market Maritime Operator"
    estimated_size = lead.get("estimated_size") or "15-150 est. (Independent)"
    pain_thesis = lead.get("pain_thesis") or ""
    ai_verified = False

    # Stage 3: Gemini 3.8 Flash Deep Intelligence & Hyper-Personalization
    if use_gemini:
        ai = await analyze_lead_with_gemini(
            dm_name=dm_name,
            dm_role=dm_role,
            company=company,
            port_hub=port_hub,
            country=country,
            region=region,
            linkedin_url=lead.get("linkedin_url", ""),
            snippet=snippet,
            website_url=website,
            website_text=combined_site_text,
            email=email,
            mx_valid=mx_ok,
            whatsapp_number=phone,
        )
        if ai:
            ai_verified = True
            dm_name = ai.get("person_name_clean") or dm_name
            dm_role = ai.get("role_clean") or dm_role
            company = ai.get("company_name_clean") or company
            operator_type = ai.get("operator_type") or operator_type
            estimated_size = ai.get("estimated_size") or estimated_size
            pain_thesis = ai.get("demurrage_pain_thesis") or pain_thesis
            ai_signals = [s for s in (ai.get("proof_signals") or []) if s]
            unique_intents = sorted(set(unique_intents + ai_signals))[:6]

            if not ai.get("is_qualified"):
                verdict = "REJECTED"
                score = min(35, int(ai.get("confidence_score") or 20))
                reject_reason = ai.get("reject_reason") or "Rejected by Gemini Maritime Analyst"
                channel = "DO_NOT_MESSAGE"
            else:
                ai_score = int(ai.get("confidence_score") or score)
                score = max(70, min(99, round((score + ai_score) / 2)))
                if mx_ok and (maritime_verified or score >= 82):
                    verdict = "AUTO_SEND_READY"
                    channel = "EMAIL_AND_LINKEDIN"
                elif is_whatsapp and maritime_verified:
                    verdict = "LINKEDIN_READY"
                    channel = "WHATSAPP_AND_LINKEDIN"
                elif maritime_verified or bool(website) or ai_score >= 82:
                    verdict = "LINKEDIN_READY"
                    channel = "LINKEDIN_FIRST"
                else:
                    verdict = "NEEDS_REVIEW"
                    channel = "LINKEDIN_FIRST"

                connect_note = ai.get("linkedin_connect_note") or connect_note
                li_dm = ai.get("linkedin_followup_dm") or li_dm
                email_subj = ai.get("cold_email_subject") or email_subj
                email_body = ai.get("cold_email_body") or email_body
                wa_msg = ai.get("whatsapp_message") or wa_msg

    if maritime_verified and not any(s.startswith("Site verified") for s in unique_intents):
        unique_intents = [f"Site verified ({len(unique_maritime)} maritime signals)", *unique_intents][:6]

    digits = re.sub(r"\D", "", phone)
    wa_link = f"https://wa.me/{digits}?text={quote(wa_msg)}" if len(digits) >= 9 else f"https://wa.me/?text={quote(wa_msg)}"

    return {
        "enriched": True,
        "decision_maker_name": dm_name,
        "decision_maker_role": dm_role,
        "company_name": company,
        "website": website,
        "whatsapp_number": phone,
        "whatsapp_link": wa_link,
        "email": email,
        "mx_valid": mx_ok,
        "maritime_verified": maritime_verified or (ai_verified and verdict in {"AUTO_SEND_READY", "LINKEDIN_READY"}),
        "buying_signals": unique_intents,
        "verdict": verdict,
        "icp_score": score,
        "reject_reason": reject_reason,
        "operator_type": operator_type,
        "estimated_size": estimated_size,
        "pain_thesis": pain_thesis,
        "recommended_channel": channel,
        "ai_verified": ai_verified,
        "linkedin_connect_note": connect_note,
        "outreach_linkedin_dm": li_dm,
        "outreach_whatsapp_msg": wa_msg,
        "cold_email_subject": email_subj,
        "cold_email_body": email_body,
        "message": f"Gemini AI [{verdict}] · Score {score}" + (f" · {email} (MX OK)" if mx_ok else ""),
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


async def _company_first_candidates(
    client: httpx.AsyncClient,
    api_key: str,
    region: str,
    country: str,
    port_hub: str,
    query: str,
    page_num: int,
    seen_urls: set[str],
    existing_names: set[str],
) -> list[dict[str, Any]]:
    """
    Path A: Discovers real independent freight/customs websites FIRST,
    then locates their Managing Director / Owner / Ops Head on LinkedIn.
    """
    found: list[dict[str, Any]] = []
    try:
        r = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": query, "num": 6, "page": page_num},
        )
        if r.status_code != 200:
            return []
        for site_item in r.json().get("organic", []):
            site_url = site_item.get("link") or ""
            site_title = site_item.get("title") or ""
            if not site_url.startswith("http") or any(bad in site_url.lower() for bad in DIRECTORY_BLACKLIST):
                continue
            if _is_enterprise_giant(f"{site_title} {site_url}") or _is_non_maritime(site_title):
                continue
            co_guess = re.split(r"\s*[\|\-–:]\s*", site_title)[0].strip()
            if not co_guess or _is_generic_company_name(co_guess) or co_guess.lower() in existing_names:
                continue

            # Find decision-maker on LinkedIn for this exact verified company
            dm_r = await client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                json={"q": f'site:linkedin.com/in/ "{co_guess}" ("Managing Director" OR "Owner" OR "Director" OR "Operations" OR "Founder")', "num": 3},
            )
            if dm_r.status_code != 200:
                continue
            for p_item in dm_r.json().get("organic", []):
                link = (p_item.get("link") or "").split("?")[0].rstrip("/")
                if "linkedin.com/in/" not in link or link in seen_urls:
                    continue
                dm_name, dm_role, parsed_co = _parse_linkedin_result(p_item.get("title") or "", p_item.get("snippet") or "", port_hub)
                if not _is_valid_person_name(dm_name):
                    continue
                final_co = parsed_co if (parsed_co and not _is_generic_company_name(parsed_co)) else co_guess
                seen_urls.add(link)
                today_str = date.today().isoformat()
                connect_note, li_dm, wa_msg, email_subj, email_body, demo_url = _compose_outreach(
                    dm_name, dm_role, final_co, port_hub, region
                )
                found.append({
                    "id": "LD-" + hashlib.md5(link.encode()).hexdigest()[:10].upper(),
                    "batch_date": today_str,
                    "company_name": final_co,
                    "region": region,
                    "country": country,
                    "port_hub": port_hub,
                    "category": "Company-First Verified Maritime Operator",
                    "headcount_est": "15-150 est. (Independent)",
                    "monthly_teu_est": "150-800 TEU/mo est.",
                    "decision_maker_name": dm_name,
                    "decision_maker_role": dm_role,
                    "linkedin_url": link,
                    "whatsapp_number": "",
                    "whatsapp_link": f"https://wa.me/?text={quote(wa_msg)}",
                    "email": "",
                    "website": site_url,
                    "linkedin_connect_note": connect_note,
                    "outreach_linkedin_dm": li_dm,
                    "outreach_whatsapp_msg": wa_msg,
                    "cold_email_subject": email_subj,
                    "cold_email_body": email_body,
                    "demo_url": demo_url,
                    "status": "new",
                    "source_mode": "company_first_gemini_v3",
                    "icp_reasons": [p_item.get("snippet") or f"Verified independent operator at {port_hub}"],
                })
                break
            if len(found) >= 2:
                break
    except Exception:
        pass
    return found


async def stream_daily_maritime_leads(
    regions: list[str] | None = None,
    count: int = 15,
    exclude_urls: set[str] | None = None,
) -> AsyncIterator[dict[str, Any]]:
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
        selected_co_queries = [
            q for q in COMPANY_FIRST_QUERIES
            if not norm_regions or "All" in norm_regions or q[0] in norm_regions
        ] or COMPANY_FIRST_QUERIES

        day_rot = (date.today().toordinal() + len(seen_urls)) % len(selected_queries)
        rotated_queries = selected_queries[day_rot:] + selected_queries[:day_rot]
        page_num = 1 + (len(seen_urls) // max(15, len(selected_queries) * 2)) % 5

        unique_regions = sorted({q[0] for q in rotated_queries})
        per_region_cap = max(2, math.ceil(count / max(1, len(unique_regions))))
        region_counts: dict[str, int] = {}

        async with httpx.AsyncClient(timeout=10.0) as client:
            # First pass: Company-First discovery in parallel across up to 4 port hubs
            co_batches = [
                (region, country, port_hub, co_q)
                for region, country, port_hub, co_q in selected_co_queries[:4]
                if region_counts.get(region, 0) < per_region_cap
            ]
            if co_batches:
                yield {
                    "type": "scanning",
                    "region": co_batches[0][0],
                    "port_hub": co_batches[0][2],
                    "extracted": extracted,
                    "target": count,
                    "message": f"Company-First parallel scan & Gemini AI audit across {len(co_batches)} port hubs...",
                }
                co_lists = await asyncio.gather(*(
                    _company_first_candidates(client, api_key, r, c, p, q, page_num, seen_urls, existing_names)
                    for r, c, p, q in co_batches
                ), return_exceptions=True)
                all_co_cands = [
                    cand for lst in co_lists if isinstance(lst, list) for cand in lst
                ]
                if all_co_cands:
                    enrichments = await asyncio.gather(*(enrich_lead_contact(c, use_gemini=True) for c in all_co_cands), return_exceptions=True)
                    for cand, enr in zip(all_co_cands, enrichments):
                        if extracted >= count:
                            break
                        if region_counts.get(cand["region"], 0) >= per_region_cap:
                            continue
                        if isinstance(enr, Exception) or enr.get("verdict") == "REJECTED":
                            continue
                        cand.update({k: v for k, v in enr.items() if k != "enriched" and k != "message"})
                        if cand["company_name"].lower() in existing_names:
                            continue
                        existing_names.add(cand["company_name"].lower())
                        extracted += 1
                        region_counts[cand["region"]] = region_counts.get(cand["region"], 0) + 1
                        yield {
                            "type": "lead",
                            "lead": cand,
                            "extracted": extracted,
                            "target": count,
                            "message": f"Gemini Verified {extracted}/{count}: {cand['decision_maker_name']} @ {cand['company_name']} [{cand['verdict']}]",
                        }

            # Second pass (+ automatic next-page top-up if strict Gemini gate leaves < count)
            sweeps = [
                (page_num, per_region_cap, False),
                ((page_num % 4) + 1, count, True),
            ]
            for sweep_page, active_cap, allow_unscraped_ai in sweeps:
                if extracted >= count:
                    break
                for region, country, port_hub, query in rotated_queries:
                    if extracted >= count:
                        break
                    if region_counts.get(region, 0) >= active_cap:
                        continue
                    yield {
                        "type": "scanning",
                        "region": region,
                        "port_hub": port_hub,
                        "extracted": extracted,
                        "target": count,
                        "message": f"Scanning & Gemini-auditing {port_hub} ({region}, p.{sweep_page})...",
                    }
                    try:
                        resp = await client.post(
                            "https://google.serper.dev/search",
                            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                            json={"q": query, "num": 10, "page": sweep_page},
                        )
                        if resp.status_code != 200:
                            continue

                        candidates: list[dict[str, Any]] = []
                        profile_lookups = 0
                        for item in resp.json().get("organic", []):
                            link = (item.get("link") or "").split("?")[0].rstrip("/")
                            title = item.get("title") or ""
                            snippet = item.get("snippet") or ""
                            if "linkedin.com/in/" not in link or link in seen_urls:
                                continue
                            if _is_enterprise_giant(f"{title} {snippet}") or _is_non_maritime(f"{title} {snippet}"):
                                continue

                            dm_name, dm_role, company = _parse_linkedin_result(title, snippet, port_hub)
                            if not _is_valid_person_name(dm_name) or not _is_decision_maker(dm_role, snippet):
                                continue

                            if not company or _is_generic_company_name(company):
                                if profile_lookups >= 2:
                                    continue
                                profile_lookups += 1
                                r2, c2 = await _resolve_company_from_profile_search(client, api_key, dm_name, link, port_hub)
                                if c2:
                                    company = c2
                                    dm_role = r2 or dm_role
                                else:
                                    continue

                            if company.lower() in existing_names:
                                continue

                            seen_urls.add(link)
                            connect_note, li_dm, wa_msg, email_subj, email_body, demo_url = _compose_outreach(
                                dm_name, dm_role, company, port_hub, region
                            )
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
                                "cold_email_subject": email_subj,
                                "cold_email_body": email_body,
                                "demo_url": demo_url,
                                "status": "new",
                                "source_mode": "live_serper_gemini_v3",
                                "icp_reasons": [snippet or f"Active operator around {port_hub}"],
                            })
                            if len(candidates) >= (4 if not allow_unscraped_ai else 6):
                                break

                        if not candidates:
                            continue

                        enrichments = await asyncio.gather(*(enrich_lead_contact(c, use_gemini=True) for c in candidates), return_exceptions=True)
                        for cand, enr in zip(candidates, enrichments):
                            if region_counts.get(region, 0) >= active_cap or extracted >= count:
                                break
                            if isinstance(enr, Exception) or enr.get("verdict") == "REJECTED":
                                continue
                            if not allow_unscraped_ai and enr.get("verdict") == "NEEDS_REVIEW" and not enr.get("website"):
                                continue

                            cand.update({k: v for k, v in enr.items() if k != "enriched" and k != "message"})
                            if cand["company_name"].lower() in existing_names:
                                continue
                            existing_names.add(cand["company_name"].lower())
                            extracted += 1
                            region_counts[region] = region_counts.get(region, 0) + 1
                            yield {
                                "type": "lead",
                                "lead": cand,
                                "extracted": extracted,
                                "target": count,
                                "message": f"Gemini Verified {extracted}/{count}: {cand['decision_maker_name']} @ {cand['company_name']} [{cand['verdict']}]",
                            }
                    except Exception:
                        continue

    if extracted < count and not api_key:
        pool = [
            p for p in MARITIME_PROSPECT_POOL
            if not norm_regions or "All" in norm_regions or p["region"] in norm_regions
        ] or MARITIME_PROSPECT_POOL
        for item in pool:
            if extracted >= count:
                break
            connect_note, li_dm, wa_msg, email_subj, email_body, demo_url = _compose_outreach(
                item["decision_maker_name"], item["decision_maker_role"], item["company_name"], item["port_hub"], item["region"]
            )
            li_url = "https://www.linkedin.com/search/results/people/?keywords=" + quote(
                f"{item['decision_maker_role']} {item['port_hub'].split('(')[0].strip()} freight"
            )
            lead = {
                "id": "LD-" + hashlib.md5(f"{today_str}:{item['company_name']}".encode()).hexdigest()[:10].upper(),
                "batch_date": today_str,
                "company_name": item["company_name"],
                "region": item["region"],
                "country": item["country"],
                "port_hub": item["port_hub"],
                "category": item["category"],
                "headcount_est": item["headcount_est"],
                "monthly_teu_est": item["monthly_teu_est"],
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
                "cold_email_subject": email_subj,
                "cold_email_body": email_body,
                "demo_url": demo_url,
                "status": "new",
                "source_mode": "curated_port_registry",
                "verdict": "LINKEDIN_READY",
                "mx_valid": False,
                "maritime_verified": True,
                "buying_signals": ["Registry Mode Sample"],
                "reject_reason": "",
                "operator_type": item["category"],
                "estimated_size": item["headcount_est"],
                "pain_thesis": "High manual arrival notice volume across port terminals.",
                "recommended_channel": "LINKEDIN_FIRST",
                "ai_verified": False,
            }
            extracted += 1
            yield {
                "type": "lead",
                "lead": lead,
                "extracted": extracted,
                "target": count,
                "message": f"Loaded {extracted}/{count}: {item['company_name']}",
            }

    yield {
        "type": "done",
        "extracted": extracted,
        "target": count,
        "message": f"Verified {extracted}/{count} ready-to-message maritime prospects.",
    }


async def generate_daily_maritime_leads(
    regions: list[str] | None = None,
    count: int = 15,
    exclude_urls: set[str] | None = None,
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    async for ev in stream_daily_maritime_leads(regions=regions, count=count, exclude_urls=exclude_urls):
        if ev["type"] == "lead":
            collected.append(ev["lead"])
    return collected[:count]
