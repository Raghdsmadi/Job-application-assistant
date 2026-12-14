"""Pick and order profile content for one job.

Tailoring only selects and reorders facts that already exist in the profile. Bullet
text is never rewritten. The only text the LLM may write is the short summary, and
that is always flagged for the owner to review.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from profiles.models import Experience, ExperienceBullet, Profile

from . import llm
from .fitcheck import SKILL_TERMS
from .profile_context import profile_as_text

STOPWORDS = set(
    """a an and are as at be by for from has have in is it its of on or our that the their this to
    we will with you your role team work working experience years skills ability strong good
    excellent knowledge including within across new using use etc job about who what can all
    other more than must should may well also be being been any per""".split()
)


@dataclass
class TailoredExperience:
    experience: Experience
    bullets: list[ExperienceBullet]


@dataclass
class TailoredCV:
    profile: Profile
    summary: str
    experiences: list[TailoredExperience]
    skill_groups: list[tuple[str, list[str]]]
    to_confirm: list[str] = field(default_factory=list)
    method: str = "rules"


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z][a-z0-9+#.\-]{1,}", text.lower()) if t not in STOPWORDS}


def job_terms(text: str) -> list[str]:
    low = text.lower()
    return [pattern for pattern in SKILL_TERMS.values() if re.search(pattern, low)]


def score_text(text: str, job_patterns: list[str], job_tokens: set[str]) -> float:
    low = text.lower()
    hits = sum(1 for p in job_patterns if re.search(p, low))
    overlap = len(_tokens(text) & job_tokens)
    return hits * 3 + overlap * 0.5


def tailor_rules(profile: Profile, job_text: str, max_bullets: int = 7) -> TailoredCV:
    patterns = job_terms(job_text)
    tokens = _tokens(job_text)

    experiences = []
    for i, exp in enumerate(profile.experiences.all()):
        limit = max_bullets if i == 0 else max(2, max_bullets // 3)
        # Most relevant first (stable sort keeps the profile's order on ties).
        ranked = sorted(
            exp.bullets.filter(confirmed=True),
            key=lambda b: score_text(f"{b.text} {' '.join(b.keywords)}", patterns, tokens),
            reverse=True,
        )
        experiences.append(TailoredExperience(exp, ranked[:limit]))

    skill_groups = []
    for group in profile.skill_groups.filter(confirmed=True):
        relevant = [s for s in group.skills if score_text(s, patterns, tokens) > 0]
        rest = [s for s in group.skills if s not in relevant]
        skill_groups.append((group.name, relevant + rest))
    # Groups with the most matches go first.
    skill_groups.sort(key=lambda g: -sum(1 for s in g[1] if score_text(s, patterns, tokens) > 0))

    return TailoredCV(
        profile=profile,
        summary=profile.summary,
        experiences=experiences,
        skill_groups=skill_groups,
        to_confirm=(
            ["Some skills or bullets are unconfirmed and were left out. Confirm them in the profile to use them."]
            if ExperienceBullet.objects.filter(experience__profile=profile, confirmed=False).exists()
            or profile.skill_groups.filter(confirmed=False).exists()
            else []
        ),
    )


TAILOR_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "bullet_ids": {
            "type": "array",
            "items": {"type": "string"},
            "description": "IDs like b12 of the bullets to include, most relevant first per role",
        },
        "summary_claims_to_check": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "bullet_ids", "summary_claims_to_check"],
    "additionalProperties": False,
}

TAILOR_SYSTEM = """You tailor a one-page CV to a job post, for the candidate to review.

Rules:
- Never invent experience, skills, numbers, employers, tools or achievements. Use only
  facts present in the profile. Do not use items marked [UNCONFIRMED].
- Choose the experience bullets (by ID, e.g. b12) that best support this application.
  Pick at most {max_bullets} for the most recent role and at most 3 for earlier roles.
  Bullets are used word for word, so just choose and order them.
- Write a professional summary of 3-4 sentences (max 75 words), first person without
  "I" at the start of sentences, as in the profile's existing summary. Rephrase and
  re-emphasise profile facts for this job; do not add new facts.
- In summary_claims_to_check, list any phrase in your summary that is an interpretation
  rather than a direct restatement of a profile fact (empty list if none)."""


def tailor(profile: Profile, job_title: str, job_text: str, max_bullets: int = 7) -> TailoredCV:
    """Rules-based selection, upgraded by the LLM when it is available."""
    base = tailor_rules(profile, job_text, max_bullets)
    if not llm.is_enabled():
        return base
    prompt = (
        f"<profile>\n{profile_as_text(profile)}\n</profile>\n\n"
        f"<job>\nTitle: {job_title}\n\n{job_text}\n</job>"
    )
    try:
        data = llm.structured_call(TAILOR_SYSTEM.format(max_bullets=max_bullets), prompt, TAILOR_SCHEMA)
    except llm.LLMUnavailable as exc:
        base.to_confirm.append(f"LLM tailoring unavailable ({exc}); used rules-based selection.")
        return base

    chosen = [int(i.lstrip("bB")) for i in data["bullet_ids"] if i.lstrip("bB").isdigit()]
    experiences = []
    for exp in profile.experiences.all():
        allowed = {b.id: b for b in exp.bullets.filter(confirmed=True)}
        picked = [allowed[i] for i in chosen if i in allowed]
        fallback = next(t.bullets for t in base.experiences if t.experience.id == exp.id)
        experiences.append(TailoredExperience(exp, picked or fallback))

    base.experiences = experiences
    base.summary = data["summary"].strip() or base.summary
    base.method = "llm"
    base.to_confirm.append("The professional summary was drafted by the LLM from your profile: read it before sending.")
    base.to_confirm.extend(f"Summary wording to check: {c}" for c in data["summary_claims_to_check"])
    return base
