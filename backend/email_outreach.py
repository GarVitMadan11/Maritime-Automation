"""
pyTan Maritime — Autonomous Staggered Cold Email Outreach Engine
Sends personalized plain-text outreach emails in a rate-limited background queue
(1 email every 45-90s with jitter, hard cap 50/run) with SQLite dedupe,
unsubscribe protection, Dry-Run mode, and live progress tracking.
"""
from __future__ import annotations

import asyncio
import os
import random
import re
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from backend.database import get_conn, log_event, row_to_lead, utc_now

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def get_smtp_status() -> dict[str, Any]:
    load_dotenv(ENV_PATH, override=True)
    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587") or "587")
    user = os.environ.get("SMTP_USER", "").strip()
    pwd = os.environ.get("SMTP_PASS", "").strip()
    from_name = os.environ.get("SMTP_FROM_NAME", "Garvit — pyTan Maritime").strip()
    return {
        "configured": bool(host and user and pwd),
        "host": host or None,
        "port": port,
        "user": user or None,
        "from_name": from_name,
    }


def compose_cold_email(lead: dict[str, Any], from_name: str = "Garvit") -> tuple[str, str]:
    dm = (lead.get("decision_maker_name") or "").strip()
    first = dm.split()[0] if dm and not dm.lower().startswith(("import", "operations", "managing", "director", "head")) else ""
    greeting = f"Hi {first}," if first else "Hello,"
    company = lead.get("company_name") or "your team"
    port_short = (lead.get("port_hub") or "your port").split("(")[0].strip()
    region = lead.get("region") or "US"

    audit_phrase = (
        "a free 30-container historical demurrage & detention audit"
        if region in {"US", "UK", "Europe", "Australia"}
        else "a quick 7-day demurrage & detention leakage audit"
    )

    subject = f"Quick question about {port_short} arrival notices — {company}"
    body = (
        f"{greeting}\n\n"
        f"I noticed you oversee operations at {company} around {port_short}.\n\n"
        f"Most independent forwarders, brokers, and drayage teams we speak with still spend hours every week "
        f"pulling Last Free Days out of carrier Arrival Notice PDFs, catching container ID typos, and chasing "
        f"drivers before daily port storage penalties kick in.\n\n"
        f"We built pyTan Maritime to automate that exact workflow: it reads multi-container carrier PDFs automatically, "
        f"tracks both port demurrage and empty-return detention clocks, fires WhatsApp driver alerts, and generates "
        f"ready-to-send carrier dispute dossier PDFs.\n\n"
        f"Would you be open to {audit_phrase} on 25-30 recent notices to see if any fees are leaking — "
        f"or a 2-minute walkthrough?\n\n"
        f"Best,\n"
        f"{from_name}\n"
        f"pyTan Maritime\n\n"
        f"---\n"
        f"If this isn't relevant to {company}, just reply 'stop' and I will not follow up."
    )
    return subject, body


def _send_smtp_sync(to_email: str, subject: str, body: str, cfg: dict[str, Any]) -> None:
    msg = EmailMessage()
    msg["From"] = f"{cfg['from_name']} <{cfg['user']}>"
    msg["To"] = to_email
    msg["Subject"] = subject
    reply_to = os.environ.get("SMTP_REPLY_TO", "").strip()
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body)

    host = cfg["host"]
    port = cfg["port"]
    user = cfg["user"]
    pwd = os.environ.get("SMTP_PASS", "").strip()

    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=20) as server:
            server.login(user, pwd)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.login(user, pwd)
            server.send_message(msg)


class CampaignManager:
    def __init__(self) -> None:
        self._task: asyncio.Task[None] | None = None
        self._stop_requested: bool = False
        self.state: dict[str, Any] = {
            "running": False,
            "dry_run": True,
            "target": 0,
            "sent": 0,
            "failed": 0,
            "skipped": 0,
            "current_recipient": None,
            "message": "Idle",
            "recent_log": [],
        }

    def get_status(self) -> dict[str, Any]:
        return {**self.state, "smtp": get_smtp_status()}

    def stop(self) -> dict[str, Any]:
        self._stop_requested = True
        if self._task and not self._task.done():
            self._task.cancel()
        self.state["running"] = False
        self.state["message"] = f"Stopped by user ({self.state['sent']}/{self.state['target']} sent)."
        return self.get_status()

    def start(
        self,
        workspace_id: str = "default",
        max_emails: int = 50,
        delay_seconds: int = 60,
        dry_run: bool = True,
        region: str = "All",
    ) -> dict[str, Any]:
        if self._task and not self._task.done():
            return self.get_status()

        cap = max(1, min(50, max_emails))
        safe_delay = max(2 if dry_run else 30, min(300, delay_seconds))
        cfg = get_smtp_status()
        if not dry_run and not cfg["configured"]:
            self.state.update({
                "running": False,
                "message": "SMTP not configured. Add SMTP_HOST, SMTP_USER, and SMTP_PASS in .env (or run in Dry-Run mode).",
            })
            return self.get_status()

        with get_conn() as conn:
            if region and region != "All":
                rows = conn.execute(
                    """
                    SELECT * FROM leads
                    WHERE workspace_id = ? AND status != 'archived'
                      AND COALESCE(verdict, 'NEEDS_REVIEW') != 'REJECTED'
                      AND (emailed_at IS NULL OR emailed_at = '')
                      AND COALESCE(unsubscribed, 0) = 0
                      AND email IS NOT NULL AND email != ''
                      AND region = ?
                    ORDER BY icp_score DESC
                    LIMIT ?
                    """,
                    (workspace_id, region, cap),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM leads
                    WHERE workspace_id = ? AND status != 'archived'
                      AND COALESCE(verdict, 'NEEDS_REVIEW') != 'REJECTED'
                      AND (emailed_at IS NULL OR emailed_at = '')
                      AND COALESCE(unsubscribed, 0) = 0
                      AND email IS NOT NULL AND email != ''
                    ORDER BY icp_score DESC
                    LIMIT ?
                    """,
                    (workspace_id, cap),
                ).fetchall()

        queue = [row_to_lead(r) for r in rows]
        if not queue:
            self.state.update({
                "running": False,
                "dry_run": dry_run,
                "target": 0,
                "sent": 0,
                "failed": 0,
                "skipped": 0,
                "current_recipient": None,
                "message": "No un-emailed leads with email addresses yet. Click 'Find Emails (Batch)' first!",
                "recent_log": [],
            })
            return self.get_status()

        self._stop_requested = False
        self.state = {
            "running": True,
            "dry_run": dry_run,
            "target": len(queue),
            "sent": 0,
            "failed": 0,
            "skipped": 0,
            "current_recipient": None,
            "message": f"Starting {'Dry-Run' if dry_run else 'Live'} campaign for {len(queue)} prospect(s)...",
            "recent_log": [],
        }
        self._task = asyncio.create_task(self._run_loop(queue, workspace_id, safe_delay, dry_run, cfg))
        return self.get_status()

    async def _run_loop(
        self,
        queue: list[dict[str, Any]],
        workspace_id: str,
        delay_seconds: int,
        dry_run: bool,
        cfg: dict[str, Any],
    ) -> None:
        try:
            for idx, lead in enumerate(queue):
                if self._stop_requested:
                    break
                to_email = (lead.get("email") or "").strip()
                if not EMAIL_RE.match(to_email):
                    self.state["skipped"] += 1
                    continue

                if lead.get("cold_email_subject") and lead.get("cold_email_body"):
                    subject = lead["cold_email_subject"]
                    body = lead["cold_email_body"]
                else:
                    subject, body = compose_cold_email(lead, from_name=cfg["from_name"])
                self.state["current_recipient"] = f"{lead['decision_maker_name']} <{to_email}>"
                self.state["message"] = (
                    f"{'[DRY-RUN] ' if dry_run else ''}Sending {idx + 1}/{len(queue)} to {lead['company_name']} ({to_email})..."
                )

                try:
                    if not dry_run:
                        await asyncio.to_thread(_send_smtp_sync, to_email, subject, body, cfg)
                        now = utc_now()
                        with get_conn() as conn:
                            conn.execute(
                                "UPDATE leads SET emailed_at = ?, status = 'contacted' WHERE id = ? AND workspace_id = ?",
                                (now, lead["id"], workspace_id),
                            )
                        log_event("COLD_EMAIL_SENT", f"Emailed {lead['company_name']} <{to_email}>", entity_id=lead["id"], workspace_id=workspace_id)
                    self.state["sent"] += 1
                    self.state["recent_log"] = (
                        [f"{'[DRY]' if dry_run else '[SENT]'} {lead['company_name']} ({to_email})"] + self.state["recent_log"]
                    )[:10]
                except Exception as exc:
                    self.state["failed"] += 1
                    self.state["recent_log"] = (
                        [f"[FAILED] {lead['company_name']} ({to_email}): {str(exc)[:60]}"] + self.state["recent_log"]
                    )[:10]

                if idx + 1 < len(queue) and not self._stop_requested:
                    jitter = random.randint(0, max(1, int(delay_seconds * 0.25)))
                    wait_s = delay_seconds + jitter
                    self.state["message"] = (
                        f"{'[DRY-RUN] ' if dry_run else ''}Sent {self.state['sent']}/{len(queue)} · Waiting {wait_s}s before next send (deliverability pacing)..."
                    )
                    await asyncio.sleep(wait_s)

            self.state["running"] = False
            self.state["current_recipient"] = None
            self.state["message"] = (
                f"{'Dry-Run' if dry_run else 'Campaign'} finished: {self.state['sent']}/{len(queue)} sent, {self.state['failed']} failed."
            )
        except asyncio.CancelledError:
            self.state["running"] = False
            self.state["current_recipient"] = None


campaign_manager = CampaignManager()
