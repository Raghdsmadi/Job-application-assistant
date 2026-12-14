"""Creating a Job from the intake form or API payload."""

from __future__ import annotations

from .. import regions
from ..models import Job
from . import intake


def create_job(url: str = "", description: str = "", title: str = "", company: str = "", location: str = "") -> Job:
    """Fetch the URL if no text was pasted, fill missing fields, and save the job."""
    hint = ""
    if url and not description.strip():
        fetched = intake.fetch_url(url)  # raises intake.FetchError
        description, hint = fetched.description, fetched.title
    if not (title and company and location):
        parsed = intake.extract_fields(description, hint_title=hint)
        title = title or parsed.title
        company = company or parsed.company
        location = location or parsed.location
    return Job.objects.create(
        url=url,
        description=description.strip(),
        title=title or "Untitled role",
        company=company or "Unknown company",
        location=location,
        region=regions.detect(location, f"{title}\n{description}"),
    )
