"""Jooble REST API (free key, one key per country): https://jooble.org/api/about"""

import hashlib

from django.conf import settings

from .. import regions
from .base import JobLead, Source, parse_date, strip_html


class Jooble(Source):
    name = "jooble"
    label = "Jooble"
    regions = (regions.UAE,)

    def _key(self, region):
        return {regions.UAE: settings.JOOBLE_KEY_UAE}.get(region, "")

    def is_configured(self):
        return bool(settings.JOOBLE_KEY_UAE)

    def search(self, keywords, location, region, limit=50):
        key = self._key(region)
        if not key:
            return []
        data = self.post_json(
            f"https://jooble.org/api/{key}",
            {"keywords": keywords.replace(",", " OR "), "location": location, "page": "1", "ResultOnPage": str(min(limit, 50))},
        )
        leads = []
        for item in data.get("jobs", []):
            link = item.get("link", "")
            ext_id = str(item.get("id") or hashlib.sha1(link.encode()).hexdigest()[:16])
            leads.append(
                JobLead(
                    source=self.name,
                    external_id=ext_id,
                    title=strip_html(item.get("title", "")),
                    company=item.get("company", ""),
                    location=item.get("location", "") or location,
                    url=link,
                    description=strip_html(item.get("snippet", "")),
                    posted_at=parse_date(item.get("updated")),
                    salary=item.get("salary", ""),
                )
            )
        return leads
