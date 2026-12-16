from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime

import requests

TIMEOUT = 20
USER_AGENT = "job-application-assistant/0.2 (personal job search tool)"


class SourceError(Exception):
    """A source could not be queried (network, auth, quota...)."""


@dataclass
class JobLead:
    source: str
    external_id: str
    title: str
    company: str
    location: str
    url: str
    description: str
    posted_at: datetime | None = None
    salary: str = ""
    extra: dict = field(default_factory=dict)


class Source:
    """One job source. ``regions`` lists the regions it can search."""

    name = ""
    label = ""
    regions: tuple[str, ...] = ()

    def is_configured(self) -> bool:
        return True

    def search(self, keywords: str, location: str, region: str, limit: int = 50) -> list[JobLead]:
        raise NotImplementedError

    # helpers
    def get_json(self, url: str, **kwargs):
        try:
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT, **kwargs)
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise SourceError(f"{self.label}: {exc}") from exc

    def post_json(self, url: str, payload: dict):
        try:
            resp = requests.post(url, json=payload, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise SourceError(f"{self.label}: {exc}") from exc


def strip_html(text: str) -> str:
    text = re.sub(r"<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"<li[^>]*>", "• ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def parse_date(value) -> datetime | None:
    """Parse a timestamp or ISO string into an aware UTC datetime."""
    from datetime import timezone

    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def matches_keywords(text: str, keywords: str) -> bool:
    """True if any comma-separated keyword phrase appears in the text."""
    low = text.lower()
    return any(k.strip().lower() in low for k in keywords.split(",") if k.strip())
