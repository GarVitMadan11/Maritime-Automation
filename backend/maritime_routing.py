"""
pyTan Maritime Ocean Routing Engine — powered by open-source `searoute` (MIT)
Computes genuine water-only shipping corridors (avoiding landmasses, routing via
Suez/Panama/Malacca/Cape) and exact nautical-mile distances between global ports.
"""
from __future__ import annotations

from typing import Any
import searoute as sr

# Global Port Coordinates [longitude, latitude] — UN/LOCODE & Port Name Lookup
PORT_COORDS: dict[str, tuple[str, list[float]]] = {
    "USNYC": ("New York / NJ (USNYC)", [-74.0445, 40.6892]),
    "NEW YORK": ("New York / NJ (USNYC)", [-74.0445, 40.6892]),
    "USSAV": ("Savannah (USSAV)", [-81.1489, 32.1286]),
    "SAVANNAH": ("Savannah (USSAV)", [-81.1489, 32.1286]),
    "USHOU": ("Houston (USHOU)", [-95.0197, 29.7265]),
    "HOUSTON": ("Houston (USHOU)", [-95.0197, 29.7265]),
    "USLAX": ("Los Angeles / Long Beach (USLAX)", [-118.2640, 33.7405]),
    "LOS ANGELES": ("Los Angeles / Long Beach (USLAX)", [-118.2640, 33.7405]),
    "LONG BEACH": ("Los Angeles / Long Beach (USLAX)", [-118.2165, 33.7542]),
    "USBAL": ("Baltimore (USBAL)", [-76.5300, 39.2540]),
    "BALTIMORE": ("Baltimore (USBAL)", [-76.5300, 39.2540]),
    "GBFXT": ("Felixstowe (GBFXT)", [1.3266, 51.9540]),
    "FELIXSTOWE": ("Felixstowe (GBFXT)", [1.3266, 51.9540]),
    "GBSOU": ("Southampton (GBSOU)", [-1.4250, 50.8960]),
    "SOUTHAMPTON": ("Southampton (GBSOU)", [-1.4250, 50.8960]),
    "NLRTM": ("Rotterdam (NLRTM)", [4.0400, 51.9490]),
    "ROTTERDAM": ("Rotterdam (NLRTM)", [4.0400, 51.9490]),
    "BEANR": ("Antwerp (BEANR)", [4.3550, 51.2750]),
    "ANTWERP": ("Antwerp (BEANR)", [4.3550, 51.2750]),
    "DEHAM": ("Hamburg (DEHAM)", [9.9350, 53.5250]),
    "HAMBURG": ("Hamburg (DEHAM)", [9.9350, 53.5250]),
    "AEJEA": ("Jebel Ali, Dubai (AEJEA)", [55.0273, 25.0112]),
    "JEBEL ALI": ("Jebel Ali, Dubai (AEJEA)", [55.0273, 25.0112]),
    "DUBAI": ("Jebel Ali, Dubai (AEJEA)", [55.0273, 25.0112]),
    "SADMM": ("Dammam (SADMM)", [50.1930, 26.5000]),
    "DAMMAM": ("Dammam (SADMM)", [50.1930, 26.5000]),
    "INNSA": ("Nhava Sheva / JNPT (INNSA)", [72.9500, 18.9500]),
    "NHAVA SHEVA": ("Nhava Sheva / JNPT (INNSA)", [72.9500, 18.9500]),
    "JNPT": ("Nhava Sheva / JNPT (INNSA)", [72.9500, 18.9500]),
    "INMUN": ("Mundra (INMUN)", [69.7050, 22.7420]),
    "MUNDRA": ("Mundra (INMUN)", [69.7050, 22.7420]),
    "INMAA": ("Chennai (INMAA)", [80.2930, 13.0840]),
    "CHENNAI": ("Chennai (INMAA)", [80.2930, 13.0840]),
    "BRSSZ": ("Santos (BRSSZ)", [-46.3050, -23.9535]),
    "SANTOS": ("Santos (BRSSZ)", [-46.3050, -23.9535]),
    "PECLL": ("Callao (PECLL)", [-77.1470, -12.0550]),
    "CALLAO": ("Callao (PECLL)", [-77.1470, -12.0550]),
    "AUSYD": ("Sydney Port Botany (AUSYD)", [151.2190, -33.9720]),
    "SYDNEY": ("Sydney Port Botany (AUSYD)", [151.2190, -33.9720]),
    "AUMEL": ("Melbourne (AUMEL)", [144.9180, -37.8180]),
    "MELBOURNE": ("Melbourne (AUMEL)", [144.9180, -37.8180]),
    "SGSIN": ("Singapore (SGSIN)", [103.8198, 1.2644]),
    "SINGAPORE": ("Singapore (SGSIN)", [103.8198, 1.2644]),
    "CNNGB": ("Ningbo (CNNGB)", [121.8450, 29.8850]),
    "NINGBO": ("Ningbo (CNNGB)", [121.8450, 29.8850]),
    "CNSHA": ("Shanghai (CNSHA)", [121.8200, 31.2300]),
    "SHANGHAI": ("Shanghai (CNSHA)", [121.8200, 31.2300]),
    "TWTXG": ("Taichung (TWTXG)", [120.5170, 24.2890]),
    "TAICHUNG": ("Taichung (TWTXG)", [120.5170, 24.2890]),
}


def resolve_port_coords(port_text: str | None) -> tuple[str, list[float]] | None:
    if not port_text:
        return None
    up = port_text.upper()
    for key, val in PORT_COORDS.items():
        if key in up:
            return val
    return None


def compute_sea_route(pol: str | None, pod: str | None) -> dict[str, Any] | None:
    origin = resolve_port_coords(pol)
    dest = resolve_port_coords(pod)
    if not origin or not dest:
        return None
    if origin[1] == dest[1]:
        return None

    route = sr.searoute(origin[1], dest[1], units="naut")
    nm = round(float(route.get("properties", {}).get("length", 0)), 1)
    # Typical container vessel service speed ~17 knots (~408 nm/day)
    est_days = max(1, round(nm / 408.0))
    return {
        "origin_label": origin[0],
        "origin_coords": origin[1],
        "destination_label": dest[0],
        "destination_coords": dest[1],
        "distance_nm": nm,
        "est_transit_days": est_days,
        "geometry": route.get("geometry"),
    }


def build_routes_geojson(shipments: list[dict[str, Any]]) -> dict[str, Any]:
    features: list[dict[str, Any]] = []
    ports_seen: dict[str, dict[str, Any]] = {}

    for s in shipments:
        pol_str = s.get("pol") or "Singapore (SGSIN)"
        pod_str = s.get("pod")
        computed = compute_sea_route(pol_str, pod_str)
        if not computed:
            continue

        features.append({
            "type": "Feature",
            "geometry": computed["geometry"],
            "properties": {
                "kind": "route",
                "shipment_id": s["id"],
                "container": s["container"],
                "vessel": s["vessel"],
                "carrier": s["carrier"],
                "status": s["status"],
                "origin": computed["origin_label"],
                "destination": computed["destination_label"],
                "distance_nm": computed["distance_nm"],
                "est_transit_days": computed["est_transit_days"],
            },
        })

        for label, coords, role in [
            (computed["origin_label"], computed["origin_coords"], "pol"),
            (computed["destination_label"], computed["destination_coords"], "pod"),
        ]:
            if label not in ports_seen:
                ports_seen[label] = {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": coords},
                    "properties": {"kind": "port", "name": label, "role": role, "status": s["status"]},
                }

    features.extend(ports_seen.values())
    return {"type": "FeatureCollection", "features": features}
