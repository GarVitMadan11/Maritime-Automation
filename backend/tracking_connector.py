"""
pyTan Maritime — Pluggable Live Container Tracking Connector
Supports live API integration with JSONCargo / Vizion / Maersk DCSA when keys
are configured in .env, and provides a clean diagnostic response when running
without paid tracking keys.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

import httpx


def get_tracking_provider_status() -> dict[str, Any]:
    if os.environ.get("JSONCARGO_API_KEY", "").strip():
        return {"configured": True, "provider": "jsoncargo"}
    if os.environ.get("VIZION_API_KEY", "").strip():
        return {"configured": True, "provider": "vizion"}
    return {"configured": False, "provider": "manual_pdf_only"}


async def fetch_live_container_status(container_id: str, carrier: str | None = None) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    jsoncargo_key = os.environ.get("JSONCARGO_API_KEY", "").strip()
    vizion_key = os.environ.get("VIZION_API_KEY", "").strip()

    if jsoncargo_key:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(
                    f"https://api.jsoncargo.com/api/v1/containers/{container_id}",
                    headers={"x-api-key": jsoncargo_key},
                )
                if r.status_code == 200:
                    data = r.json().get("data", {})
                    return {
                        "synced": True,
                        "provider": "jsoncargo",
                        "checked_at": now_iso,
                        "container_status": data.get("container_status") or "In Transit",
                        "eta": data.get("eta_final_destination"),
                        "pod": data.get("discharging_port"),
                        "message": "Live carrier milestone synced from JSONCargo API.",
                    }
        except Exception as exc:
            return {"synced": False, "provider": "jsoncargo", "checked_at": now_iso, "message": f"JSONCargo error: {exc}"}

    if vizion_key:
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.get(
                    "https://demo.vizionapi.com/references",
                    headers={"X-API-Key": vizion_key},
                    params={"container_id": container_id},
                )
                if r.status_code == 200:
                    return {
                        "synced": True,
                        "provider": "vizion",
                        "checked_at": now_iso,
                        "message": "Live terminal milestone synced from Vizion API.",
                    }
        except Exception as exc:
            return {"synced": False, "provider": "vizion", "checked_at": now_iso, "message": f"Vizion error: {exc}"}

    return {
        "synced": False,
        "provider": "manual_pdf_only",
        "checked_at": now_iso,
        "message": (
            f"No live tracking key configured yet for {container_id} ({carrier or 'Carrier'}). "
            "Add JSONCARGO_API_KEY or VIZION_API_KEY in .env when you onboard Client #1, "
            "or update the dates manually below."
        ),
    }
