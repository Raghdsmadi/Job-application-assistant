"""Adzuna job search API (free key): https://developer.adzuna.com/"""

from django.conf import settings

from .. import regions
from .base import JobLead, Source, parse_date, strip_html

COUNTRY = {regions.EUROPE: "de"}


class Adzuna(Source):
    name = "adzuna"
    label = "Adzuna"
    regions = (regions.EUROPE,)

    def is_configured(self):
        return bool(settings.ADZUNA_APP_ID and settings.ADZUNA_APP_KEY)

    def search(self, keywords, location, region, limit=50):
        country = settings.ADZUNA_COUNTRY or COUNTRY.get(region, "de")
        data = self.get_json(
            f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
            params={
                "app_id": settings.ADZUNA_APP_ID,
                "app_key": settings.ADZUNA_APP_KEY,
                "what_or": keywords.replace(",", " "),
                "where": location,
                "results_per_page": min(limit, 50),
                "max_days_old": 14,
                "sort_by": "date",
                "content-type": "application/json",
            },
        )
        leads = []
        for item in data.get("results", []):
            salary = ""
            if item.get("salary_min"):
                salary = f"{item['salary_min']:,.0f}-{item.get('salary_max') or item['salary_min']:,.0f} EUR/year"
            leads.append(
                JobLead(
                    source=self.name,
                    external_id=str(item.get("id", "")),
                    title=item.get("title", "").strip(),
                    company=(item.get("company") or {}).get("display_name", ""),
                    location=(item.get("location") or {}).get("display_name", ""),
                    url=item.get("redirect_url", ""),
                    description=strip_html(item.get("description", "")),
                    posted_at=parse_date(item.get("created")),
                    salary=salary,
                )
            )
        return leads
