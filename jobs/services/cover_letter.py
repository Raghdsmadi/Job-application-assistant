"""Cover letter / application email drafting.

With the LLM: a draft grounded in the profile, plus a list of claims to check.
Without it: a plain template filled only with profile facts and the strongest
matching bullets, which she then edits.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from docx.shared import Pt

from profiles.models import Profile

from . import llm
from .cv_docx import _font, _new_document, _spacing, to_bytes
from .profile_context import profile_as_text
from .tailoring import TailoredCV


@dataclass
class CoverLetter:
    subject: str
    body: str
    to_confirm: list[str] = field(default_factory=list)
    method: str = "rules"


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def draft_rules(cv: TailoredCV, job_title: str, company: str) -> CoverLetter:
    profile = cv.profile
    current = cv.experiences[0] if cv.experiences else None
    highlights = [b.text.rstrip(".") for b in (current.bullets[:3] if current else [])]
    role = f"{current.experience.title} at {current.experience.company}" if current else profile.headline
    lines = [
        f"Dear {company} hiring team,",
        "",
        f"I am applying for the {job_title} position at {company}. I am currently working as a {role}, "
        f"with {float(profile.years_experience):g}+ years of experience.",
        "",
        "Some of the work most relevant to this role:",
    ]
    lines += [f"- {_lower_first(h)[:1].upper() + _lower_first(h)[1:]}." for h in highlights]
    lines += [
        "",
        "[Add one or two sentences on why this company and this role interest you.]",
        "",
        "My CV is attached. I would welcome the chance to talk about how I can help your team.",
        "",
        "Kind regards,",
        profile.full_name,
        " | ".join(x for x in (profile.email, profile.phone) if x),
    ]
    return CoverLetter(
        subject=f"Application: {job_title} - {profile.full_name}",
        body="\n".join(lines),
        to_confirm=["Fill in the bracketed sentence about why this company interests you."],
    )


LETTER_SCHEMA = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
        "claims_to_check": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["subject", "body", "claims_to_check"],
    "additionalProperties": False,
}

LETTER_SYSTEM = """You draft a short cover letter (or application email) for the candidate to edit and send herself.

Rules:
- Use only facts in the profile. Never invent experience, numbers, tools, employers,
  results, or reasons for interest. Do not use items marked [UNCONFIRMED].
- If a good letter needs something the profile does not say (e.g. why she wants this
  company), write a bracketed placeholder like [why this company] instead of guessing.
- 180-260 words, plain and direct, no clichés ("I am thrilled", "passionate", "perfect fit").
- Address the hiring team; sign with her name, email and phone.
- claims_to_check lists every statement that interprets or connects profile facts in a way
  she should verify, plus each placeholder."""


def draft(cv: TailoredCV, job_title: str, company: str, job_text: str, kind: str = "letter") -> CoverLetter:
    base = draft_rules(cv, job_title, company)
    if not llm.is_enabled():
        return base
    form = "a short application email (120-180 words)" if kind == "email" else "a cover letter"
    prompt = (
        f"Write {form}.\n\n<profile>\n{profile_as_text(cv.profile)}\n</profile>\n\n"
        f"<job>\nTitle: {job_title}\nCompany: {company}\n\n{job_text}\n</job>"
    )
    try:
        data = llm.structured_call(LETTER_SYSTEM, prompt, LETTER_SCHEMA)
    except llm.LLMUnavailable as exc:
        base.to_confirm.append(f"LLM drafting unavailable ({exc}); used the template.")
        return base
    return CoverLetter(
        subject=data["subject"],
        body=data["body"].strip(),
        to_confirm=["Drafted by the LLM from your profile: read every sentence before sending."]
        + data["claims_to_check"],
        method="llm",
    )


def build_docx(letter: CoverLetter, profile: Profile) -> bytes:
    doc = _new_document(margins=1.0)
    p = doc.add_paragraph()
    _spacing(p, after=2)
    _font(p.add_run(profile.full_name), "Verdana", 14, bold=True)
    p = doc.add_paragraph()
    _spacing(p, after=14)
    _font(p.add_run(" | ".join(x for x in (profile.location, profile.email, profile.phone) if x)), "Arial", 9)
    for para in letter.body.split("\n"):
        p = doc.add_paragraph()
        _spacing(p, after=4, line=1.15)
        _font(p.add_run(para), "Arial", 10.5)
    doc.styles["Normal"].font.size = Pt(10.5)
    return to_bytes(doc)
