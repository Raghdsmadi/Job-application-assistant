"""Use cases shared by the web views and the REST API."""

from __future__ import annotations

from django.core.files.base import ContentFile
from django.utils import timezone
from django.utils.text import slugify

from profiles.models import Profile

from ..models import FitCheck, GeneratedDocument, Job
from . import cover_letter, cv_docx, fitcheck, tailoring


class NoProfile(Exception):
    pass


def _profile() -> Profile:
    profile = Profile.get_active()
    if profile is None:
        raise NoProfile("No profile yet. Run: python manage.py seed_profile")
    return profile


def run_fit_check(job: Job, use_llm: bool | None = None) -> tuple[FitCheck, str]:
    """Returns the saved check and an LLM error message ('' if none)."""
    result = fitcheck.run_fit_check(
        _profile(), job.title, job.company, job.location, job.description, region=job.region, use_llm=use_llm
    )
    check = FitCheck.objects.create(
        job=job,
        verdict=result.verdict,
        method=result.method,
        score=result.score,
        hard_blockers=result.hard_blockers,
        concerns=result.concerns,
        strengths=result.strengths,
        missing_skills=result.missing_skills,
        summary=result.summary,
    )
    job.verdict = result.verdict
    job.save(update_fields=["verdict", "updated_at"])
    return check, result.llm_error


def _filename(job: Job, kind: str, ext: str = "docx") -> str:
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M")
    return f"{slugify(job.company)[:30]}_{slugify(job.title)[:40]}_{kind}_{stamp}.{ext}"


def generate_cv(job: Job, template: str = "two_column") -> GeneratedDocument:
    if template not in cv_docx.TEMPLATES:
        raise ValueError(f"Unknown template {template!r}")
    profile = _profile()
    # The single-column layout has more room for experience bullets.
    max_bullets = 9 if template == "classic" else 7
    cv = tailoring.tailor(profile, job.title, job.description, max_bullets=max_bullets)
    data = cv_docx.build_cv(cv, template)
    doc = GeneratedDocument(job=job, kind=GeneratedDocument.Kind.CV, template=template, to_confirm=cv.to_confirm)
    doc.file.save(_filename(job, f"CV-{template}"), ContentFile(data), save=True)
    return doc


def generate_cover_letter(job: Job, kind: str = "letter") -> GeneratedDocument:
    profile = _profile()
    cv = tailoring.tailor_rules(profile, job.description)
    letter = cover_letter.draft(cv, job.title, job.company, job.description, kind=kind)
    text = f"Subject: {letter.subject}\n\n{letter.body}"
    doc = GeneratedDocument(
        job=job,
        kind=GeneratedDocument.Kind.COVER_LETTER,
        template=kind,
        text=text,
        to_confirm=letter.to_confirm,
    )
    doc.file.save(_filename(job, "CoverLetter"), ContentFile(cover_letter.build_docx(letter, profile)), save=True)
    return doc
