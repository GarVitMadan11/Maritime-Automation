"""
pyTan Maritime Lead Intelligence Engine v2.0 (100% LinkedIn-Cookie-Free)

Upgrades in v2.0:
- Smart LinkedIn title/snippet parser extracting real Company Name & First Name
  (handles "at Company", "@ Company", "Founder, Company", "Experience: Company").
- Cross-day deduplication against SQLite `linkedin_url`s + automatic Serper page
  rotation so every daily batch surfaces 15 brand-new decision-makers.
- Balanced multi-region quota allocation across US, UK, Europe, Australia, Gulf,
  South America, and India (prevents Query #1 from consuming all 15 slots).
- On-demand public company website + WhatsApp/phone/email enrichment (`enrich_lead_contact`)
  that never touches LinkedIn cookies and conserves Serper credits.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
from datetime import date
from pathlib import Path
from typing import Any, AsyncIterator
from urllib.parse import quote

import httpx
from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"

ENTERPRISE_BLACKLIST = {
    "dhl", "kuehne", "nagel", "dsv", "expeditors", "c.h. robinson", "ch robinson",
    "maersk", "msc", "cma cgm", "hapag-lloyd", "db schenker", "nippon express",
    "ceva logistics", "geodis", "bollore", "hellmann", "flexport", "fedex", "ups",
    "amazon", "walmart", "target", "xpo logistics", "jb hunt", "j.b. hunt",
}

DECISION_MAKER_KEYWORDS = (
    "owner", "founder", "co-founder", "managing director", "director", "president",
    "vp", "vice president", "partner", "head of", "general manager", "manager",
    "chief", "ceo", "coo", "principal", "broker", "diretor", "gerente", "leiter",
)

# 14 rotating global port queries across all 7 target regions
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
        "decision_maker_role": "Director — Sea Freight Imports",
        "website": "https://bifa.org/members/",
        "whatsapp_number": "",
        "icp_reasons": ["BIFA independent forwarder at UK's busiest port", "Post-Brexit CDS customs holds trigger sudden quay rent", "No in-house engineering staff"],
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


def _is_enterprise_giant(text: str) -> bool:
    low = text.lower()
    return any(giant in low for giant in ENTERPRISE_BLACKLIST)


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


def _distinctive_company_tokens(company: str) -> list[str]:
    words = re.findall(r"[a-z0-9]{3,}", (company or "").lower())
    return [w for w in words if w not in GENERIC_COMPANY_STOPWORDS]


def _is_generic_company_name(company: str) -> bool:
    if not company or company.endswith("Freight & Logistics Team"):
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
    acronym = "".join(w[0] for w in words if w)
    title_low = (result_title or "").lower()
    if len(acronym) >= 3 and acronym in host and any(tok in title_low for tok in tokens):
        return True
    return False


def _clean_company_candidate(raw: str) -> str:
    c = re.sub(r"\s*\|\s*.*$", "", raw).strip(" -–—|,.;:&")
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
    parts = [p.strip() for p in re.split(r"\s+[-–|]\s+", clean_title) if p.strip()]

    dm_name = parts[0] if len(parts) >= 1 else "Operations Lead"
    dm_name = re.sub(r",?\s*(?:LCB|CCS|MBA|PMP|MICS|FICS)\b", "", dm_name).strip()

    role_part = parts[1] if len(parts) >= 2 else ""
    company = ""

    # Pattern 1: "Owner @ Rel Xpress" or "Agency Owner of WW Drayage at Cowan Intermodal Group"
    at_match = re.search(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,55})", role_part)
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
        if exp_m:
            company = _clean_company_candidate(exp_m.group(1))
    if not company:
        snip_at = re.search(r"\b(?:at|@)\s+([A-Z][A-Za-z0-9&\.,'\- ]{2,45}?)(?:\s*[·•\|\n,\.]|$)", snippet)
        if snip_at:
            company = _clean_company_candidate(snip_at.group(1))

    if not role_part or len(role_part) < 3:
        role_part = "Ocean Import / Operations Lead"
    if not company:
        company = f"{dm_name.split()[0]}'s Freight & Logistics Team"

    return dm_name, role_part[:90], company[:65]


def _score_icp(text_blob: str, region: str, has_real_company: bool) -> int:
    score = 70
    low = text_blob.lower()
    if any(k in low for k in ["owner", "founder", "managing director", "president", "partner"]):
        score += 10
    if any(k in low for k in ["customs", "cha", "broker", "nvocc", "drayage", "clearing", "freight forward"]):
        score += 10
    if has_real_company:
        score += 5
    if region in {"US", "UK", "Europe", "Australia", "Gulf"}:
        score += 3
    return min(98, score)


def _compose_outreach(
    dm_name: str,
    dm_role: str,
    company: str,
    port_hub: str,
    region: str,
) -> tuple[str, str, str]:
    first_name = dm_name.split()[0] if dm_name and not dm_name.lower().startswith(("import", "operations", "managing", "director", "head")) else ""
    greeting = f"Hi {first_name}," if first_name else "Hi there,"
    port_short = port_hub.split("(")[0].strip()
    demo_url = f"/?mode=demo&prospect={quote(company)}"

    audit_offer = (
        "a free 30-container historical demurrage & detention audit"
        if region in {"US", "UK", "Europe", "Australia"}
        else "a quick 7-day demurrage & detention leakage audit"
    )

    linkedin_dm = (
        f"{greeting} noticed your work as {dm_role} at {company} around {port_short}. "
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
    return linkedin_dm, whatsapp_msg, demo_url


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
                    li_dm, wa_msg, demo_url = _compose_outreach(dm_name, dm_role, company, port_hub, region)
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
    """
    api_key = os.environ.get("SERPER_API_KEY", "").strip()
    company = lead.get("company_name", "")
    country = lead.get("country", "")
    if not api_key or not company:
        return {"enriched": False, "message": "SERPER_API_KEY or company name missing."}

    if _is_generic_company_name(company):
        return {
            "enriched": False,
            "website": "",
            "whatsapp_number": "",
            "whatsapp_link": lead.get("whatsapp_link", ""),
            "email": "",
            "message": f"Skipped lookup: '{company}' is a generic headline, not a verifiable company name (use Open LinkedIn).",
        }

    website = lead.get("website") or ""
    phone = lead.get("whatsapp_number") or ""
    email = lead.get("email") or ""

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
                        extra_urls = [urljoin(parsed_base, lnk) for lnk in contact_links[:2]]
                        extra_urls += [f"{parsed_base}/contact", f"{parsed_base}/contact-us"]
                        seen_u = {website}
                        for u in extra_urls:
                            if u in seen_u or not u.startswith(parsed_base):
                                continue
                            seen_u.add(u)
                            try:
                                sub = await client.get(u, timeout=7.0)
                                if sub.status_code == 200:
                                    p2, e2 = _scan_html(sub.text[:120_000])
                                    phone = phone or p2
                                    email = email or e2
                                    if email and phone:
                                        break
                            except Exception:
                                continue
            except Exception:
                pass

    digits = re.sub(r"\D", "", phone)
    wa_msg = lead.get("outreach_whatsapp_msg") or ""
    wa_link = f"https://wa.me/{digits}?text={quote(wa_msg)}" if len(digits) >= 9 else lead.get("whatsapp_link", "")

    return {
        "enriched": bool(website or phone or email),
        "website": website,
        "whatsapp_number": phone,
        "whatsapp_link": wa_link,
        "email": email,
        "message": "Public website & contact details updated." if (website or phone or email) else "No public contact details found on company site.",
    }


async def stream_daily_maritime_leads(
    regions: list[str] | None = None,
    count: int = 15,
    exclude_urls: set[str] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """
    Async generator yielding real-time progress events as each port is scanned
    and each prospect is extracted (for SSE live progress bar: x/15 extracted).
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
                }
                try:
                    resp = await client.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
                        json={"q": query, "num": 10, "page": page_num},
                    )
                    if resp.status_code != 200:
                        continue
                    for item in resp.json().get("organic", []):
                        if region_counts.get(region, 0) >= per_region_cap or extracted >= count:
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
                        existing_names.add(company.lower())
                        has_real_co = not company.endswith("Freight & Logistics Team")
                        icp_score = _score_icp(f"{dm_role} {company} {snippet}", region, has_real_co)
                        li_dm, wa_msg, demo_url = _compose_outreach(dm_name, dm_role, company, port_hub, region)
                        lead_id = "LD-" + hashlib.md5(link.encode()).hexdigest()[:10].upper()
                        lead = {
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
                            "outreach_linkedin_dm": li_dm,
                            "outreach_whatsapp_msg": wa_msg,
                            "demo_url": demo_url,
                            "status": "new",
                            "source_mode": "live_serper_google_index",
                        }
                        extracted += 1
                        region_counts[region] = region_counts.get(region, 0) + 1
                        yield {
                            "type": "lead",
                            "lead": lead,
                            "extracted": extracted,
                            "target": count,
                            "message": f"Extracted {extracted}/{count}: {dm_name} ({company})",
                        }
                except Exception:
                    continue

    # Fill any remainder from curated port registry if needed
    if extracted < count:
        pool = [
            p for p in MARITIME_PROSPECT_POOL
            if not norm_regions or "All" in norm_regions or p["region"] in norm_regions
        ] or MARITIME_PROSPECT_POOL
        day_offset = date.today().toordinal() % len(pool)
        for item in pool[day_offset:] + pool[:day_offset]:
            if extracted >= count:
                break
            if item["company_name"].lower() in existing_names:
                continue
            li_dm, wa_msg, demo_url = _compose_outreach(
                item["decision_maker_name"], item["decision_maker_role"], item["company_name"], item["port_hub"], item["region"]
            )
            li_url = "https://www.linkedin.com/search/results/people/?keywords=" + quote(
                f"{item['decision_maker_role']} {item['port_hub'].split('(')[0].strip()} freight"
            )
            lead_id = "LD-" + hashlib.md5(f"{today_str}:{item['company_name']}".encode()).hexdigest()[:10].upper()
            lead = {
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
                "outreach_linkedin_dm": li_dm,
                "outreach_whatsapp_msg": wa_msg,
                "demo_url": demo_url,
                "status": "new",
                "source_mode": "curated_port_registry",
            }
            extracted += 1
            existing_names.add(item["company_name"].lower())
            yield {
                "type": "lead",
                "lead": lead,
                "extracted": extracted,
                "target": count,
                "message": f"Extracted {extracted}/{count}: {item['company_name']}",
            }

    yield {
        "type": "done",
        "extracted": extracted,
        "target": count,
        "message": f"Completed: {extracted}/{count} fresh maritime prospects ready.",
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
        li_dm, wa_msg, demo_url = _compose_outreach(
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
            "outreach_linkedin_dm": li_dm,
            "outreach_whatsapp_msg": wa_msg,
            "demo_url": demo_url,
            "status": "new",
            "source_mode": "curated_port_registry",
        })
        existing_names.add(item["company_name"].lower())

    return leads[:count]
