"""Serialise the profile into a compact, ID-tagged form for the LLM.

IDs let the model point at existing facts (e.g. "use bullet b7") instead of writing
new claims, which is how the app keeps generated documents grounded in the profile.
"""

from profiles.models import Profile


def profile_as_text(profile: Profile) -> str:
    lines = [
        f"Name: {profile.full_name}",
        f"Headline: {profile.headline}",
        f"Location: {profile.location}",
        f"Years of professional experience: {profile.years_experience}",
        f"Open to relocation: {'yes' if profile.open_to_relocation else 'no'}",
        f"Target locations: {', '.join(profile.target_locations)}",
        f"Authorised to work without sponsorship in: {', '.join(profile.work_authorizations) or 'unknown'}",
        f"Needs sponsorship elsewhere: {'yes' if profile.needs_sponsorship_abroad else 'no'}",
        "",
        "REGIONS (visa need and salary expectation):",
        *[
            f"- {r.get_region_display()}: needs visa: {'yes' if r.needs_visa else 'no'}; "
            f"expected salary: {r.salary_display}{'' if r.confirmed else ' [UNCONFIRMED]'}"
            for r in profile.regions.all()
        ],
        "",
        "SUMMARY:",
        profile.summary,
        "",
        "SKILLS:",
    ]
    for group in profile.skill_groups.all():
        lines.append(f"- {group.name}: {', '.join(group.skills)}")
    lines += ["", "EXPERIENCE:"]
    for exp in profile.experiences.all():
        lines.append(f"{exp.title}, {exp.company} | {exp.location} | {exp.start} - {exp.end}")
        if exp.description:
            lines.append(f"  ({exp.description})")
        for bullet in exp.bullets.all():
            flag = "" if bullet.confirmed else " [UNCONFIRMED]"
            lines.append(f"  [b{bullet.id}] {bullet.text}{flag}")
    lines += ["", "EDUCATION, CERTIFICATIONS AND TRAINING:"]
    for cred in profile.credentials.all():
        parts = [cred.name, cred.issuer, cred.date, cred.details]
        lines.append(f"- ({cred.kind}) " + ", ".join(p for p in parts if p))
    lines += ["", "LANGUAGES: " + ", ".join(str(lang) for lang in profile.languages.all())]
    facts = list(profile.facts.all())
    if facts:
        lines += ["", "OTHER FACTS:"]
        for fact in facts:
            flag = "" if fact.confirmed else " [UNCONFIRMED]"
            lines.append(f"- {fact.key}: {fact.value}{flag}")
    return "\n".join(lines)
