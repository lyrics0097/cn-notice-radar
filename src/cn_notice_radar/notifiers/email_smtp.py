"""SMTP email notifier with anti-loop custom MIME headers (X-Radar-Auto: true)."""

from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Any, Callable

from ..models import NoticeItem
from .base import NotifierPlugin


class SmtpEmailNotifier(NotifierPlugin):
    """Sends UTF-8 alert emails with X-Radar-Auto header to prevent automation loops."""

    def __init__(
        self,
        host: str,
        port: int = 465,
        use_ssl: bool = True,
        username: str = "",
        password: str = "",
        password_env: str = "RADAR_SMTP_PASSWORD",
        sender: str = "",
        recipients: list[str] | None = None,
        timeout_seconds: float = 15.0,
        smtp_ssl_cls: Callable[..., Any] | None = None,
        smtp_cls: Callable[..., Any] | None = None,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.use_ssl = bool(use_ssl)
        self.username = username
        self.password = password or os.environ.get(password_env, "")
        self.sender = sender or username
        self.recipients = [r for r in (recipients or []) if r]
        self.timeout_seconds = float(timeout_seconds)
        self._smtp_ssl_cls = smtp_ssl_cls or smtplib.SMTP_SSL
        self._smtp_cls = smtp_cls or smtplib.SMTP

    def build_message(self, items: list[NoticeItem], source_name: str) -> EmailMessage:
        msg = EmailMessage()
        msg["Subject"] = f"[CN-Notice-Radar] {source_name} ({len(items)} new match)"
        msg["From"] = self.sender
        msg["To"] = ", ".join(self.recipients)
        msg["X-Radar-Auto"] = "true"
        msg["Auto-Submitted"] = "auto-generated"

        lines = [f"Source: {source_name}", f"Matched announcements: {len(items)}", ""]
        for idx, item in enumerate(items, start=1):
            lines.append(f"{idx}. {item.title}")
            lines.append(f"   URL: {item.url}")
            lines.append(f"   Keywords: {', '.join(item.matched_keywords) or '*'}")
            if item.wechat_urls:
                lines.append(f"   WeChat: {', '.join(item.wechat_urls)}")
            if item.ocr_text:
                lines.append(f"   OCR Excerpt: {' '.join(item.ocr_text.split())[:200]}")
            lines.append("")
        msg.set_content("\n".join(lines), subtype="plain", charset="utf-8")
        return msg

    def send(self, items: list[NoticeItem], source_name: str) -> None:
        if not items or not self.recipients:
            return
        msg = self.build_message(items, source_name)
        tls_context = ssl.create_default_context()
        if self.use_ssl:
            if self._smtp_ssl_cls is smtplib.SMTP_SSL:
                client_cm = self._smtp_ssl_cls(
                    self.host, self.port, timeout=self.timeout_seconds, context=tls_context
                )
            else:
                try:
                    client_cm = self._smtp_ssl_cls(
                        self.host, self.port, timeout=self.timeout_seconds, context=tls_context
                    )
                except TypeError:
                    client_cm = self._smtp_ssl_cls(
                        self.host, self.port, timeout=self.timeout_seconds
                    )
        else:
            client_cm = self._smtp_cls(self.host, self.port, timeout=self.timeout_seconds)

        with client_cm as client:
            if not self.use_ssl and hasattr(client, "starttls"):
                if self._smtp_cls is smtplib.SMTP:
                    client.starttls(context=tls_context)
                else:
                    try:
                        client.starttls(context=tls_context)
                    except TypeError:
                        client.starttls()
            if self.username and self.password:
                client.login(self.username, self.password)
            client.send_message(msg)
