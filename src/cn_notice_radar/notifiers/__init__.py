"""Notifier plugin factory."""

from __future__ import annotations

from ..models import NotifierConfig
from .base import NotifierPlugin
from .console import ConsoleNotifier
from .email_smtp import SmtpEmailNotifier
from .webhook import WebhookNotifier, build_webhook_payload


def create_notifier_plugin(cfg: NotifierConfig) -> NotifierPlugin:
    ntype = cfg.type.lower()
    opts = cfg.options
    if ntype == "console":
        return ConsoleNotifier()
    if ntype == "webhook":
        return WebhookNotifier(
            url=str(opts.get("url", "")),
            provider=str(opts.get("provider", "generic")),
            timeout_seconds=float(opts.get("timeout_seconds", 10.0)),
        )
    if ntype == "smtp_email":
        return SmtpEmailNotifier(
            host=str(opts.get("host", "")),
            port=int(opts.get("port", 465)),
            use_ssl=bool(opts.get("use_ssl", True)),
            username=str(opts.get("username", "")),
            password=str(opts.get("password", "")),
            password_env=str(opts.get("password_env", "RADAR_SMTP_PASSWORD")),
            sender=str(opts.get("sender", "")),
            recipients=list(opts.get("recipients", [])),
            timeout_seconds=float(opts.get("timeout_seconds", 15.0)),
        )
    raise ValueError(f"Unsupported notifier type: {cfg.type!r}")


__all__ = [
    "NotifierPlugin",
    "ConsoleNotifier",
    "WebhookNotifier",
    "SmtpEmailNotifier",
    "build_webhook_payload",
    "create_notifier_plugin",
]
