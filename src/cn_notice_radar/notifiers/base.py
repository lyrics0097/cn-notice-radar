"""Abstract base class for cn-notice-radar notifiers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import NoticeItem


class NotifierPlugin(ABC):
    """Dispatches matched announcements to an external channel."""

    @abstractmethod
    def send(self, items: list[NoticeItem], source_name: str) -> None:
        """Deliver one or more matched NoticeItem records."""
