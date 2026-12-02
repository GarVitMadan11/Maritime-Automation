"""
pyTan Maritime Operations — Multi-Tenant Persistence Layer (SQLite / PostgreSQL-ready)
Supports isolated client workspaces via `workspace_id` with automatic safe migration.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DATA_DIR = Path(os.environ.get("PYTAN_DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "pytan_maritime.db"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS shipments (
                id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL DEFAULT 'default',
                created_at TEXT NOT NULL,
                vessel TEXT NOT NULL,
                voyage TEXT,
                container TEXT NOT NULL,
                equipment_type TEXT DEFAULT '40HC',
                seal_no TEXT,
                carrier TEXT NOT NULL,
                mbl TEXT,
                hbl TEXT,
                pol TEXT,
                pod TEXT NOT NULL,
                terminal TEXT,
                eta TEXT,
                deadline TEXT,
                deadline_source TEXT DEFAULT 'explicit',
                free_days INTEGER DEFAULT 5,
                days_left INTEGER,
                detention_days_left INTEGER DEFAULT 7,
                daily_tariff_usd INTEGER DEFAULT 245,
                accrued_exposure_usd INTEGER DEFAULT 0,
                customs_status TEXT DEFAULT 'cleared',
                freight_hold TEXT DEFAULT 'released',
                status TEXT NOT NULL,
                accuracy INTEGER DEFAULT 100,
                failures_json TEXT DEFAULT '[]',
                source_file TEXT,
                raw_excerpt TEXT,
                whatsapp_chased_at TEXT,
                dispute_generated_at TEXT
            );

            CREATE TABLE IF NOT EXISTS leads (
                id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL DEFAULT 'default',
                batch_date TEXT NOT NULL,
                created_at TEXT NOT NULL,
                company_name TEXT NOT NULL,
                region TEXT NOT NULL,
                country TEXT NOT NULL,
                port_hub TEXT NOT NULL,
                category TEXT NOT NULL,
                headcount_est TEXT NOT NULL,
                monthly_teu_est TEXT NOT NULL,
                icp_score INTEGER NOT NULL,
                icp_reasons_json TEXT DEFAULT '[]',
                decision_maker_name TEXT NOT NULL,
                decision_maker_role TEXT NOT NULL,
                linkedin_url TEXT NOT NULL,
                whatsapp_number TEXT,
                whatsapp_link TEXT,
                email TEXT,
                website TEXT,
                outreach_linkedin_dm TEXT NOT NULL,
                linkedin_connect_note TEXT DEFAULT '',
                outreach_whatsapp_msg TEXT NOT NULL,
                demo_url TEXT NOT NULL,
                status TEXT DEFAULT 'new',
                source_mode TEXT DEFAULT 'registry',
                verdict TEXT DEFAULT 'NEEDS_REVIEW',
                mx_valid INTEGER NOT NULL DEFAULT 0,
                maritime_verified INTEGER NOT NULL DEFAULT 0,
                buying_signals_json TEXT DEFAULT '[]',
                reject_reason TEXT DEFAULT '',
                operator_type TEXT DEFAULT '',
                estimated_size TEXT DEFAULT '',
                pain_thesis TEXT DEFAULT '',
                recommended_channel TEXT DEFAULT 'LINKEDIN_FIRST',
                cold_email_subject TEXT DEFAULT '',
                cold_email_body TEXT DEFAULT '',
                ai_verified INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                workspace_id TEXT NOT NULL DEFAULT 'default',
                timestamp TEXT NOT NULL,
                event_type TEXT NOT NULL,
                entity_id TEXT,
                summary TEXT NOT NULL,
                metadata_json TEXT DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS hitl_actions (
                id TEXT PRIMARY KEY,
                workspace_id TEXT NOT NULL DEFAULT 'default',
                shipment_id TEXT,
                container TEXT NOT NULL,
                action_type TEXT NOT NULL,
                recipient TEXT NOT NULL,
                title TEXT NOT NULL,
                subject TEXT DEFAULT '',
                draft_body TEXT NOT NULL,
                channel_url TEXT DEFAULT '',
                urgency TEXT DEFAULT 'high',
                exposure_usd INTEGER DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL,
                approved_at TEXT
            );
            """
        )
        # Safe migrations for pre-existing local SQLite databases
        _ensure_column(conn, "shipments", "workspace_id", "TEXT NOT NULL DEFAULT 'default'")
        _ensure_column(conn, "leads", "workspace_id", "TEXT NOT NULL DEFAULT 'default'")
        _ensure_column(conn, "leads", "linkedin_connect_note", "TEXT DEFAULT ''")
        _ensure_column(conn, "leads", "emailed_at", "TEXT")
        _ensure_column(conn, "leads", "unsubscribed", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "leads", "verdict", "TEXT DEFAULT 'NEEDS_REVIEW'")
        _ensure_column(conn, "leads", "mx_valid", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "leads", "maritime_verified", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "leads", "buying_signals_json", "TEXT DEFAULT '[]'")
        _ensure_column(conn, "leads", "reject_reason", "TEXT DEFAULT ''")
        _ensure_column(conn, "leads", "operator_type", "TEXT DEFAULT ''")
        _ensure_column(conn, "leads", "estimated_size", "TEXT DEFAULT ''")
        _ensure_column(conn, "leads", "pain_thesis", "TEXT DEFAULT ''")
        _ensure_column(conn, "leads", "recommended_channel", "TEXT DEFAULT 'LINKEDIN_FIRST'")
        _ensure_column(conn, "leads", "cold_email_subject", "TEXT DEFAULT ''")
        _ensure_column(conn, "leads", "cold_email_body", "TEXT DEFAULT ''")
        _ensure_column(conn, "leads", "ai_verified", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "audit_events", "workspace_id", "TEXT NOT NULL DEFAULT 'default'")


def log_event(
    event_type: str,
    summary: str,
    entity_id: str | None = None,
    metadata: dict[str, Any] | None = None,
    workspace_id: str = "default",
) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO audit_events (workspace_id, timestamp, event_type, entity_id, summary, metadata_json) VALUES (?, ?, ?, ?, ?, ?)",
            (workspace_id, utc_now(), event_type, entity_id, summary, json.dumps(metadata or {})),
        )


def row_to_shipment(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["failures"] = json.loads(d.pop("failures_json", "[]") or "[]")
    return d


def row_to_lead(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["icp_reasons"] = json.loads(d.pop("icp_reasons_json", "[]") or "[]")
    d["buying_signals"] = json.loads(d.pop("buying_signals_json", "[]") or "[]")
    d["mx_valid"] = bool(d.get("mx_valid", 0))
    d["maritime_verified"] = bool(d.get("maritime_verified", 0))
    d["ai_verified"] = bool(d.get("ai_verified", 0))
    return d


def row_to_event(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["metadata"] = json.loads(d.pop("metadata_json", "{}") or "{}")
    return d


def row_to_hitl_action(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)
