"""
pyTan Maritime — Country-Specific Port Demurrage & Detention Tariff Slab Engine
Models realistic regional free-day allowances, local currencies, and tiered
daily escalation slabs across US, Australia, UK, Europe, Dubai/GCC, LATAM, and India.
"""
from __future__ import annotations

from typing import Any

# Each profile: (region_key, currency, symbol, usd_fx, free_days_dry, free_days_reefer, slabs_dry, slabs_reefer)
# slabs = [(max_overdue_day, daily_rate_in_local_currency), ...]
REGIONAL_TARIFFS: dict[str, dict[str, Any]] = {
    "US": {
        "region_label": "United States",
        "currency": "USD",
        "symbol": "$",
        "fx_to_usd": 1.0,
        "free_days_dry": 4,
        "free_days_reefer": 2,
        "slabs_20": [(4, 215), (9, 310), (999, 420)],
        "slabs_40": [(4, 275), (9, 395), (999, 540)],
        "slabs_rf": [(3, 450), (7, 580), (999, 695)],
        "keywords": ["NEW YORK", "USNYC", "SAVANNAH", "USSAV", "HOUSTON", "USHOU", "LOS ANGELES", "LONG BEACH", "USLAX", "BALTIMORE", "NORFOLK", "USA"],
    },
    "AU": {
        "region_label": "Australia",
        "currency": "AUD",
        "symbol": "A$",
        "fx_to_usd": 0.65,
        "free_days_dry": 3,
        "free_days_reefer": 2,
        "slabs_20": [(4, 185), (9, 285), (999, 390)],
        "slabs_40": [(4, 240), (9, 365), (999, 495)],
        "slabs_rf": [(3, 390), (7, 520), (999, 640)],
        "keywords": ["SYDNEY", "AUSYD", "MELBOURNE", "AUMEL", "BRISBANE", "FREMANTLE", "AUSTRALIA"],
    },
    "UK": {
        "region_label": "United Kingdom",
        "currency": "GBP",
        "symbol": "£",
        "fx_to_usd": 1.27,
        "free_days_dry": 5,
        "free_days_reefer": 3,
        "slabs_20": [(5, 55), (10, 95), (999, 145)],
        "slabs_40": [(5, 85), (10, 140), (999, 210)],
        "slabs_rf": [(4, 155), (8, 225), (999, 295)],
        "keywords": ["FELIXSTOWE", "GBFXT", "SOUTHAMPTON", "GBSOU", "LONDON", "UK", "UNITED KINGDOM"],
    },
    "EU": {
        "region_label": "Western Europe",
        "currency": "EUR",
        "symbol": "€",
        "fx_to_usd": 1.08,
        "free_days_dry": 4,
        "free_days_reefer": 3,
        "slabs_20": [(5, 75), (10, 125), (999, 185)],
        "slabs_40": [(5, 110), (10, 175), (999, 250)],
        "slabs_rf": [(4, 185), (8, 260), (999, 340)],
        "keywords": ["ROTTERDAM", "NLRTM", "ANTWERP", "BEANR", "HAMBURG", "DEHAM", "BREMERHAVEN", "NETHERLANDS", "BELGIUM", "GERMANY"],
    },
    "UAE": {
        "region_label": "UAE / Gulf",
        "currency": "AED",
        "symbol": "AED ",
        "fx_to_usd": 0.272,
        "free_days_dry": 5,
        "free_days_reefer": 3,
        "slabs_20": [(5, 180), (10, 320), (999, 520)],
        "slabs_40": [(5, 340), (10, 580), (999, 920)],
        "slabs_rf": [(4, 550), (8, 850), (999, 1250)],
        "keywords": ["JEBEL ALI", "AEJEA", "DUBAI", "SHARJAH", "UAE", "UNITED ARAB", "DAMMAM", "SADMM", "JEDDAH", "SOHAR"],
    },
    "IN": {
        "region_label": "India",
        "currency": "USD",
        "symbol": "$",
        "fx_to_usd": 1.0,
        "free_days_dry": 5,
        "free_days_reefer": 3,
        "slabs_20": [(5, 45), (10, 85), (999, 135)],
        "slabs_40": [(5, 85), (10, 155), (999, 230)],
        "slabs_rf": [(4, 145), (8, 220), (999, 310)],
        "keywords": ["NHAVA", "JNPT", "INNSA", "MUNDRA", "INMUN", "CHENNAI", "INMAA", "COCHIN", "PIPAVAV", "INDIA"],
    },
    "LATAM": {
        "region_label": "South America",
        "currency": "USD",
        "symbol": "$",
        "fx_to_usd": 1.0,
        "free_days_dry": 5,
        "free_days_reefer": 3,
        "slabs_20": [(5, 95), (10, 150), (999, 220)],
        "slabs_40": [(5, 145), (10, 225), (999, 320)],
        "slabs_rf": [(4, 240), (8, 340), (999, 450)],
        "keywords": ["SANTOS", "BRSSZ", "CALLAO", "PECLL", "CARTAGENA", "VALPARAISO", "BRAZIL", "PERU", "CHILE", "COLOMBIA"],
    },
}


def detect_port_tariff_profile(pod: str | None) -> dict[str, Any]:
    up = (pod or "").upper()
    for profile in REGIONAL_TARIFFS.values():
        if any(k in up for k in profile["keywords"]):
            return profile
    return REGIONAL_TARIFFS["US"]


def calculate_regional_tariff(
    pod: str | None,
    equipment_type: str | None,
    days_overdue: int = 0,
) -> dict[str, Any]:
    profile = detect_port_tariff_profile(pod)
    eq = (equipment_type or "40HC").upper()
    if "RF" in eq:
        slabs = profile["slabs_rf"]
        std_free = profile["free_days_reefer"]
    elif eq.startswith("20"):
        slabs = profile["slabs_20"]
        std_free = profile["free_days_dry"]
    else:
        slabs = profile["slabs_40"]
        std_free = profile["free_days_dry"]

    tier1_local = slabs[0][1]
    tier1_usd = round(tier1_local * profile["fx_to_usd"])

    accrued_local = 0
    for day_num in range(1, max(0, days_overdue) + 1):
        for limit, rate in slabs:
            if day_num <= limit:
                accrued_local += rate
                break

    accrued_usd = round(accrued_local * profile["fx_to_usd"])
    return {
        "region_label": profile["region_label"],
        "currency": profile["currency"],
        "symbol": profile["symbol"],
        "standard_free_days": std_free,
        "daily_rate_local": tier1_local,
        "daily_rate_usd": tier1_usd,
        "accrued_local": accrued_local,
        "accrued_usd": accrued_usd,
        "slab_summary": f"Days 1-{slabs[0][0]}: {profile['symbol']}{slabs[0][1]}/d · Days {slabs[0][0]+1}-{slabs[1][0]}: {profile['symbol']}{slabs[1][1]}/d · Thereafter: {profile['symbol']}{slabs[2][1]}/d",
    }
