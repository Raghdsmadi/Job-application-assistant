"""Arbeitnow job board API (no key, Germany-focused): https://www.arbeitnow.com/blog/job-board-api"""

from .. import regions
from .base import JobLead, Source, matches_keywords, parse_date, strip_html


class Arbeitnow(Source):
    name = "arbeitnow"
    label = "Arbeitnow"
    regions = (regions.EUROPE,)
    pages = 3  # the feed has no search; read the newest pages and filter locally

    def search(self, keywords, location, region, limit=50):
        leads = []
        for page in range(1, self.pages + 1):
            data = self.get_json("https://www.arbeitnow.com/api/job-board-api", params={"page": page})
            for item in data.get("data", []):
                text = f"{item.get('title', '')} {' '.join(item.get('tags') or [])} {item.get('description', '')}"
                if not matches_keywords(text, keywords):
                    continue
                leads.append(
                    JobLead(
                        source=self.name,
                        external_id=str(item.get("slug", "")),
                        title=item.get("title", "").strip(),
                        company=item.get("company_name", ""),
                        location=(item.get("location") or "") + (" (remote)" if item.get("remote") else ""),
                        url=item.get("url", ""),
                        description=strip_html(item.get("description", "")),
                        posted_at=parse_date(item.get("created_at")),
                    )
                )
            if len(leads) >= limit or not data.get("links", {}).get("next"):
                break
        return leads[:limit]
