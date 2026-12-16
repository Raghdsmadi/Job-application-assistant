"""Remotive remote-jobs API (no key). Their terms ask for a link back to the original post
and only a few requests a day, which the daily run respects."""

from .. import regions
from .base import JobLead, Source, parse_date, strip_html

# Remote roles she can actually take from Jordan: worldwide or regions that include it.
OPEN_TO = ("worldwide", "anywhere", "emea", "middle east", "mena", "jordan", "asia", "utc+2", "utc+3", "gmt+2", "gmt+3")


class Remotive(Source):
    name = "remotive"
    label = "Remotive"
    regions = (regions.OTHER,)

    def search(self, keywords, location, region, limit=50):
        leads, seen = [], set()
        for phrase in [k.strip() for k in keywords.split(",") if k.strip()][:3]:
            data = self.get_json("https://remotive.com/api/remote-jobs", params={"search": phrase, "limit": limit})
            for item in data.get("jobs", []):
                ext_id = str(item.get("id", ""))
                if ext_id in seen:
                    continue
                seen.add(ext_id)
                where = (item.get("candidate_required_location") or "worldwide").lower()
                if not any(term in where for term in OPEN_TO):
                    continue
                leads.append(
                    JobLead(
                        source=self.name,
                        external_id=ext_id,
                        title=item.get("title", "").strip(),
                        company=item.get("company_name", ""),
                        location=f"Remote ({item.get('candidate_required_location') or 'anywhere'})",
                        url=item.get("url", ""),
                        description=strip_html(item.get("description", "")),
                        posted_at=parse_date(item.get("publication_date")),
                        salary=item.get("salary", ""),
                    )
                )
        return leads[:limit]
