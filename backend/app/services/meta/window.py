"""Messaging-window policy, checked on the server before every outbound message.

WhatsApp: free-form replies only within 24 h of the customer's last message; after that only an
approved template. Instagram: 24 h; with the HUMAN_AGENT tag (if the app has that permission) up
to 7 days; after that nothing.
"""

from datetime import datetime, timedelta
from enum import StrEnum

STANDARD_WINDOW = timedelta(hours=24)
HUMAN_AGENT_WINDOW = timedelta(days=7)


class Allowed(StrEnum):
    FREE_FORM = "free_form"  # any message
    TEMPLATE_ONLY = "template_only"  # WhatsApp: approved templates only
    HUMAN_AGENT = "human_agent"  # Instagram: only with the HUMAN_AGENT tag
    CLOSED = "closed"  # nothing may be sent


class WindowClosed(Exception):
    def __init__(self, allowed: Allowed) -> None:
        super().__init__(f"Messaging window: {allowed}")
        self.allowed = allowed


def allowed(
    channel: str,
    last_customer_message_at: datetime | None,
    now: datetime,
    *,
    human_agent_enabled: bool = False,
) -> Allowed:
    age = None if last_customer_message_at is None else now - last_customer_message_at
    if channel == "whatsapp":
        return (
            Allowed.FREE_FORM
            if age is not None and age < STANDARD_WINDOW
            else Allowed.TEMPLATE_ONLY
        )
    if channel == "instagram":
        if age is None:
            return Allowed.CLOSED  # Instagram never allows the business to message first
        if age < STANDARD_WINDOW:
            return Allowed.FREE_FORM
        if human_agent_enabled and age < HUMAN_AGENT_WINDOW:
            return Allowed.HUMAN_AGENT
        return Allowed.CLOSED
    raise ValueError(f"Unknown channel: {channel}")


def check(
    channel: str,
    last_customer_message_at: datetime | None,
    now: datetime,
    *,
    is_template: bool = False,
    human_agent_tag: bool = False,
    human_agent_enabled: bool = False,
) -> None:
    """Raise WindowClosed unless this send is allowed right now."""
    a = allowed(channel, last_customer_message_at, now, human_agent_enabled=human_agent_enabled)
    if a == Allowed.FREE_FORM:
        return
    if a == Allowed.TEMPLATE_ONLY and is_template:
        return
    if a == Allowed.HUMAN_AGENT and human_agent_tag:
        return
    raise WindowClosed(a)
