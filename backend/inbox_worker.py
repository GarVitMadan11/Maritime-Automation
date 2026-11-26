"""
pyTan Maritime — Live Shared-Inbox PDF-Attachment Auto-Ingestion Worker
Supports:
  1. IMAP/SSL (Gmail App Password, Fastmail, Zoho, Rackspace) — extracts BOTH
     plain-text email bodies AND all PDF attachments (fixing v1's attachment skip!).
  2. Microsoft 365 Graph API (`MS_GRAPH_ACCESS_TOKEN` + `MS_GRAPH_MAILBOX`).
"""
from __future__ import annotations

import base64
import email as email_lib
import imaplib
import os
from typing import Any

import httpx

from backend.extractor import extract_maritime_document


def get_inbox_config_status() -> dict[str, Any]:
    imap_email = os.environ.get("MARITIME_EMAIL", "").strip()
    imap_pass = os.environ.get("MARITIME_APP_PASS", "").strip()
    imap_host = os.environ.get("MARITIME_IMAP_HOST", "imap.gmail.com").strip()
    ms_token = os.environ.get("MS_GRAPH_ACCESS_TOKEN", "").strip()
    ms_mailbox = os.environ.get("MS_GRAPH_MAILBOX", "").strip()

    provider = "unconfigured"
    if ms_token and ms_mailbox:
        provider = "microsoft_365_graph"
    elif imap_email and imap_pass and imap_email != "YOUR_OPS_EMAIL@gmail.com":
        provider = "imap_ssl"

    return {
        "configured": provider != "unconfigured",
        "provider": provider,
        "mailbox": ms_mailbox or (imap_email if provider == "imap_ssl" else None),
        "imap_host": imap_host if provider == "imap_ssl" else None,
        "subject_filter": os.environ.get("MARITIME_SUBJECT_FILTER", "Arrival Notice"),
        "supports_pdf_attachments": True,
    }


def _sync_imap_unread(max_emails: int = 10) -> list[dict[str, Any]]:
    host = os.environ.get("MARITIME_IMAP_HOST", "imap.gmail.com").strip()
    port = int(os.environ.get("MARITIME_IMAP_PORT", "993"))
    account = os.environ.get("MARITIME_EMAIL", "").strip()
    password = os.environ.get("MARITIME_APP_PASS", "").strip()
    subject_kw = os.environ.get("MARITIME_SUBJECT_FILTER", "Arrival Notice").strip()

    ingested: list[dict[str, Any]] = []
    conn = imaplib.IMAP4_SSL(host, port)
    try:
        conn.login(account, password)
        conn.select("INBOX")
        status, uid_data = conn.uid("SEARCH", None, f'(UNSEEN SUBJECT "{subject_kw}")')
        if status != "OK" or not uid_data or uid_data == [b""]:
            return []

        uids = uid_data[0].split()[-max_emails:]
        for uid in uids:
            st, msg_data = conn.uid("FETCH", uid, "(RFC822)")
            if st != "OK" or not msg_data or not msg_data[0]:
                continue
            raw_bytes = msg_data[0][1]
            parsed = email_lib.message_from_bytes(raw_bytes)
            pdf_found = False

            if parsed.is_multipart():
                for part in parsed.walk():
                    ctype = part.get_content_type()
                    fname = part.get_filename() or ""
                    if ctype == "application/pdf" or fname.lower().endswith(".pdf"):
                        payload = part.get_payload(decode=True)
                        if payload:
                            pdf_found = True
                            ingested.append(extract_maritime_document(fname or f"email_{uid.decode()}.pdf", payload))

            if not pdf_found:
                ingested.append(extract_maritime_document(f"email_{uid.decode()}.eml", raw_bytes))

            conn.uid("STORE", uid, "+FLAGS", "\\Seen")
    finally:
        try:
            conn.close()
            conn.logout()
        except Exception:
            pass
    return ingested


async def _sync_ms_graph_unread(max_emails: int = 10) -> list[dict[str, Any]]:
    token = os.environ.get("MS_GRAPH_ACCESS_TOKEN", "").strip()
    mailbox = os.environ.get("MS_GRAPH_MAILBOX", "").strip()
    subject_kw = os.environ.get("MARITIME_SUBJECT_FILTER", "Arrival Notice").strip()

    headers = {"Authorization": f"Bearer {token}"}
    url = (
        f"https://graph.microsoft.com/v1.0/users/{mailbox}/mailFolders/inbox/messages"
        f"?$filter=isRead eq false&$top={max_emails}&$expand=attachments"
    )
    ingested: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()
        for msg in resp.json().get("value", []):
            subj = msg.get("subject", "")
            if subject_kw.lower() not in subj.lower():
                continue
            pdf_found = False
            for att in msg.get("attachments", []):
                name = att.get("name", "")
                if name.lower().endswith(".pdf") and att.get("contentBytes"):
                    pdf_bytes = base64.b64decode(att["contentBytes"])
                    ingested.append(extract_maritime_document(name, pdf_bytes))
                    pdf_found = True
            if not pdf_found:
                body_txt = (msg.get("body") or {}).get("content", "")
                ingested.append(extract_maritime_document(f"outlook_{msg.get('id', 'msg')[:8]}.txt", body_txt.encode("utf-8")))
            # Mark read
            await client.patch(
                f"https://graph.microsoft.com/v1.0/users/{mailbox}/messages/{msg['id']}",
                headers={**headers, "Content-Type": "application/json"},
                json={"isRead": True},
            )
    return ingested


async def sync_inbox_now(max_emails: int = 10) -> dict[str, Any]:
    cfg = get_inbox_config_status()
    if not cfg["configured"]:
        return {
            "status": "not_configured",
            "provider": "unconfigured",
            "documents_ingested": 0,
            "extractions": [],
            "message": "Set MARITIME_EMAIL + MARITIME_APP_PASS (IMAP) or MS_GRAPH_ACCESS_TOKEN + MS_GRAPH_MAILBOX in .env to enable live inbox polling.",
        }

    if cfg["provider"] == "microsoft_365_graph":
        extractions = await _sync_ms_graph_unread(max_emails=max_emails)
    else:
        extractions = _sync_imap_unread(max_emails=max_emails)

    return {
        "status": "synced",
        "provider": cfg["provider"],
        "mailbox": cfg["mailbox"],
        "documents_ingested": len(extractions),
        "extractions": extractions,
    }
