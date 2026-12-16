"""Automatic job discovery: query the sources, store new jobs, fit-check them."""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError
from django.utils import timezone

from profiles.models import Profile

from .. import regions
from ..models import DiscoveryRun, Job, SearchQuery
from ..sources import SourceError, enabled_sources
from . import fitcheck

logger = logging.getLogger(__name__)

DEFAULT_QUERIES = [
    (regions.UAE, "application support, technical support engineer, ERP consultant, EAM, IT support", "Dubai"),
    (regions.EUROPE, "application support, technical support engineer, ERP consultant, EAM, IT support", "Germany"),
    (regions.OTHER, "application support, technical support, ERP", ""),
]


def ensure_default_queries():
    if not SearchQuery.objects.exists():
        SearchQuery.objects.bulk_create(
            SearchQuery(region=r, keywords=k, location=l) for r, k, l in DEFAULT_QUERIES
        )


def run(use_llm: bool = False) -> DiscoveryRun:
    """Search every enabled query with every source that covers its region.

    The fit check uses the rules by default so a daily run costs nothing; pass
    use_llm=True to also run the LLM on each new job.
    """
    ensure_default_queries()
    profile = Profile.get_active()
    report = DiscoveryRun.objects.create()
    cutoff = timezone.now() - timedelta(days=settings.DISCOVERY_MAX_AGE_DAYS)
    sources = enabled_sources()

    for query in SearchQuery.objects.filter(enabled=True):
        for source in (s for s in sources if query.region in s.regions):
            try:
                leads = source.search(query.keywords, query.location, query.region)
            except SourceError as exc:
                logger.warning("%s", exc)
                report.errors.append(str(exc))
                continue
            report.found += len(leads)
            for lead in leads:
                if not lead.external_id or not lead.title:
                    continue
                if lead.posted_at and lead.posted_at < cutoff:
                    continue
                if Job.objects.filter(source=lead.source, external_id=lead.external_id).exists():
                    continue
                region = regions.detect(lead.location, lead.title)
                if region == regions.OTHER and query.region != regions.OTHER:
                    region = query.region
                try:
                    job = Job.objects.create(
                        title=lead.title[:200],
                        company=(lead.company or "Unknown company")[:200],
                        location=lead.location[:200],
                        region=region,
                        url=lead.url[:500],
                        description=lead.description or lead.title,
                        source=lead.source,
                        external_id=lead.external_id[:200],
                        posted_at=lead.posted_at,
                        salary=lead.salary[:120],
                        is_new=True,
                    )
                except IntegrityError:
                    continue
                report.added += 1
                if profile:
                    if _fit_check(job, use_llm) in (fitcheck.APPLY, fitcheck.LONG_SHOT):
                        report.matches += 1
    report.errors = list(dict.fromkeys(report.errors))
    report.save()
    return report


def _fit_check(job: Job, use_llm: bool) -> str:
    from .workflow import run_fit_check

    check, _ = run_fit_check(job, use_llm=use_llm)
    return check.verdict
