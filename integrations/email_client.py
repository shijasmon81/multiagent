"""
EMAIL CLIENT (Gmail via IMAP)
------------------------------
Uses Python's built-in imaplib — no extra dependencies beyond gmail app password.

GMAIL IMAP CONCEPTS:
  - Gmail IMAP host: imap.gmail.com, port 993 (SSL)
  - Folders: INBOX, [Gmail]/Sent, [Gmail]/Starred, etc.
  - Messages are fetched by UID, then parsed with the email stdlib
  - "UNSEEN" flag = unread. We search for UNSEEN and fetch those UIDs.
  - App Password: regular Gmail password won't work — you need a 16-char App Password
    from myaccount.google.com > Security > App passwords
"""

import os
import imaplib
import email as emaillib
from email.header import decode_header


class EmailClient:
    def __init__(self):
        self.email_addr = os.getenv("GMAIL_EMAIL")
        self.password = os.getenv("GMAIL_APP_PASSWORD", "").replace(" ", "")
        self.available = bool(self.email_addr and self.password)
        self._conn = None

        if self.available:
            try:
                self._connect()
                print(f"[EmailClient] Connected as {self.email_addr}")
            except Exception as e:
                print(f"[EmailClient] Connection failed: {e} — falling back to mock")
                self.available = False

    def _connect(self) -> None:
        self._conn = imaplib.IMAP4_SSL("imap.gmail.com", 993)
        self._conn.login(self.email_addr, self.password)

    def get_unread_emails(self, limit: int = 10) -> list[dict]:
        """Fetch unread emails from INBOX."""
        if not self.available:
            return []
        try:
            self._conn.select("INBOX")
            _, uids = self._conn.search(None, "UNSEEN")
            uid_list = uids[0].split()[-limit:]  # most recent N unread
            emails = []
            for uid in uid_list:
                _, data = self._conn.fetch(uid, "(RFC822)")
                raw = data[0][1]
                msg = emaillib.message_from_bytes(raw)
                emails.append({
                    "id": f"email_{uid.decode()}",
                    "from": self._decode_header(msg["From"]),
                    "subject": self._decode_header(msg["Subject"]),
                    "body": self._extract_body(msg),
                    "received_at": msg["Date"],
                    "read": False,
                    "priority": "medium",
                })
            return emails
        except Exception as e:
            print(f"[EmailClient] Error fetching emails: {e}")
            return []

    def mark_read(self, uid: str) -> None:
        if not self.available:
            return
        try:
            numeric_uid = uid.replace("email_", "")
            self._conn.store(numeric_uid.encode(), "+FLAGS", "\\Seen")
        except Exception as e:
            print(f"[EmailClient] Could not mark read: {e}")

    def _decode_header(self, value: str) -> str:
        if not value:
            return ""
        decoded_parts = decode_header(value)
        parts = []
        for part, charset in decoded_parts:
            if isinstance(part, bytes):
                parts.append(part.decode(charset or "utf-8", errors="replace"))
            else:
                parts.append(part)
        return "".join(parts)

    def _extract_body(self, msg) -> str:
        """Extract plain text body from email, handling multipart."""
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    payload = part.get_payload(decode=True)
                    if payload:
                        return payload.decode("utf-8", errors="replace")[:500]
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                return payload.decode("utf-8", errors="replace")[:500]
        return ""

    def close(self) -> None:
        if self._conn:
            try:
                self._conn.logout()
            except Exception:
                pass
