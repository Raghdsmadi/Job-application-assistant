"""Fit check: compare a job post against the profile.

Hard blockers (location, visa/sponsorship, required years, mandatory languages and
certifications) are checked first by deterministic rules, so they never depend on
the LLM. The LLM, when available, adds a richer read of the post; it can add
blockers but can never remove one found by the rules.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from profiles.models import Profile

from . import llm
from .profile_context import profile_as_text

APPLY, LONG_SHOT, SKIP = "apply", "long_shot", "skip"

# Terms that commonly appear in tech / support / ERP job posts. Used to estimate skill
# overlap without an LLM. Each entry: canonical name -> regex alternatives.
SKILL_TERMS: dict[str, str] = {
    "Python": r"python",
    "Django": r"django",
    "Flask": r"flask",
    "FastAPI": r"fastapi",
    "JavaScript": r"javascript|\bjs\b",
    "TypeScript": r"typescript",
    "React": r"react(?:\.js|js)?",
    "Next.js": r"next\.?js",
    "Node.js": r"node\.?js",
    "Java": r"\bjava\b(?!script)",
    "C#": r"c#|\.net\b",
    "C++": r"c\+\+",
    "Go": r"\bgolang\b",
    "PHP": r"\bphp\b",
    "SQL": r"\bsql\b|t-sql|pl/sql",
    "PostgreSQL": r"postgres(?:ql)?",
    "MySQL": r"mysql",
    "Oracle DB": r"oracle database|oracle db",
    "HTML/CSS": r"\bhtml\b|\bcss\b",
    "REST APIs": r"\brest(?:ful)?\b",
    "SOAP": r"\bsoap\b",
    "JSON": r"\bjson\b",
    "XML": r"\bxml\b",
    "Postman": r"postman",
    "Webhooks": r"webhooks?",
    "OAuth": r"oauth",
    "Integrations": r"integrations?",
    "ERP": r"\berp\b",
    "Infor": r"\binfor\b",
    "EAM / CMMS": r"\beam\b|\bcmms\b|asset management|maintenance management",
    "SAP": r"\bsap\b",
    "Oracle EBS / Fusion": r"oracle (?:ebs|fusion|e-business)",
    "Microsoft Dynamics": r"dynamics 365|\bd365\b|microsoft dynamics",
    "Salesforce": r"salesforce",
    "ServiceNow": r"servicenow",
    "Jira": r"\bjira\b",
    "Power BI": r"power ?bi",
    "Tableau": r"tableau",
    "Reporting / dashboards": r"dashboards?|reporting",
    "Git": r"\bgit\b|github|gitlab",
    "Docker": r"docker",
    "Kubernetes": r"kubernetes|\bk8s\b",
    "AWS": r"\baws\b|amazon web services",
    "Azure": r"azure",
    "GCP": r"\bgcp\b|google cloud",
    "Linux": r"linux",
    "Windows": r"windows",
    "macOS": r"mac ?os",
    "Active Directory": r"active directory|entra id",
    "Microsoft 365": r"microsoft 365|office 365|\bm365\b|\bo365\b",
    "VMware": r"vmware",
    "Networking (TCP/IP, DNS, DHCP)": r"tcp/ip|\bdns\b|\bdhcp\b|networking",
    "VLANs / routing / switching": r"vlans?|routing|switching",
    "ITIL / service management": r"\bitil\b|service management|incident management|problem management",
    "SLAs": r"\bslas?\b",
    "Ticketing / helpdesk": r"ticket(?:s|ing)?|help ?desk|service desk",
    "Root cause analysis": r"root cause",
    "Troubleshooting": r"troubleshoot(?:ing)?",
    "Requirements gathering": r"requirements? gathering|business requirements|requirement workshops?",
    "Implementation / go-live": r"implementation|go-live|go live|rollout",
    "Testing / UAT": r"\buat\b|user acceptance|testing",
    "User training": r"(?:end[- ]?)?user training|train(?:ing)? users",
    "Documentation": r"documentation",
    "Automation": r"automat(?:e|ion|ing)",
    "Machine learning": r"machine learning|\bml\b",
    "Data analysis": r"data analysis|analytics",
}

LANGUAGES = [
    "Arabic", "English", "German", "French", "Dutch", "Spanish", "Italian", "Portuguese",
    "Swedish", "Danish", "Norwegian", "Finnish", "Polish", "Czech", "Hungarian", "Romanian",
    "Greek", "Turkish", "Russian", "Hebrew", "Hindi", "Urdu", "Chinese", "Mandarin",
    "Japanese", "Korean", "Luxembourgish", "Flemish",
]

CERTIFICATIONS = {
    "PMP": r"\bpmp\b",
    "PRINCE2": r"prince2",
    "ITIL": r"\bitil\b(?: v?[34])?(?: foundation)? certif",
    "CISSP": r"cissp",
    "CISM": r"\bcism\b",
    "CompTIA Security+": r"security\+",
    "CompTIA A+": r"comptia a\+|\ba\+ certif",
    "CCNA": r"\bccna\b",
    "CCNP": r"\bccnp\b",
    "AWS certification": r"aws certified|aws certification",
    "Azure certification": r"azure (?:administrator|fundamentals|certif)|\baz-\d{3}\b",
    "Microsoft certification": r"\bmcsa\b|\bmcse\b|microsoft certified",
    "SAP certification": r"sap certif",
    "Salesforce certification": r"salesforce certif",
    "Scrum certification": r"\bcsm\b|\bpsm\b|scrum master certif",
    "Infor certification": r"infor certif",
    "HxGN EAM certification": r"hxgn eam certif|hexagon eam certif",
}

STRONG_WORDS = r"required|requirement|must|mandatory|essential|fluent|fluency|native|proficien|c1|c2|business[- ]level"
SOFT_WORDS = r"\bplus\b|nice to have|advantage|advantageous|preferred|desirable|bonus|beneficial"

SPONSORSHIP_BLOCKERS = [
    r"(?:no|not offer(?:ing)?|unable to (?:offer|provide)|cannot (?:offer|provide)|will not (?:offer|provide)|does not (?:offer|provide)) (?:visa )?sponsorship",
    r"(?:unable|not able|cannot|can't|will not|won't) (?:to )?sponsor",
    r"must (?:already )?(?:have|hold|possess) (?:the |a )?(?:valid )?(?:right|authori[sz]ation|eligibility|permit) to work",
    r"must be (?:legally )?(?:eligible|authori[sz]ed) to work",
    r"without (?:the need for )?(?:visa )?sponsorship",
    r"(?:us|u\.s\.|eu|uk) citizens?(?:hip)? (?:only|required)",
    r"security clearance",
]

LOCAL_ONLY = [
    r"must (?:be based|reside|live) in",
    r"local candidates only",
    r"no relocation",
    r"relocation (?:is )?not (?:provided|offered|available)",
    r"candidates (?:currently )?(?:based|residing) in",
]

REMOTE_RESTRICTED = r"remote[^.\n]{0,40}\((?:us|usa|uk|eu|europe|emea|canada)[^)]*only\)|remote[^.\n]{0,40}(?:us|usa|uk|canada)[- ]only"

UAE = ["dubai", "abu dhabi", "sharjah", "uae", "united arab emirates"]
EUROPE = [
    "europe", "eu", "emea", "germany", "berlin", "munich", "hamburg", "frankfurt", "netherlands",
    "amsterdam", "rotterdam", "the hague", "eindhoven", "belgium", "brussels", "france", "paris",
    "spain", "madrid", "barcelona", "portugal", "lisbon", "italy", "milan", "rome", "ireland",
    "dublin", "sweden", "stockholm", "denmark", "copenhagen", "norway", "oslo", "finland",
    "helsinki", "poland", "warsaw", "krakow", "czech", "prague", "austria", "vienna",
    "switzerland", "zurich", "geneva", "luxembourg", "estonia", "tallinn", "lithuania", "latvia",
    "hungary", "budapest", "romania", "bucharest", "greece", "athens", "cyprus", "malta",
    "united kingdom", "uk", "london", "manchester", "edinburgh",
]
REGION_ALIASES = {"europe": EUROPE, "dubai": UAE, "uae": UAE, "jordan": ["jordan", "amman"]}


@dataclass
class FitResult:
    verdict: str
    score: int
    method: str = "rules"
    hard_blockers: list[str] = field(default_factory=list)
    concerns: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    summary: str = ""
    llm_error: str = ""


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[.\n;•●▪·]+", text) if s.strip()]


def _profile_corpus(profile: Profile) -> str:
    parts = [profile.summary, profile.headline, " ".join(profile.all_skills())]
    for exp in profile.experiences.all():
        parts.append(exp.title)
        for bullet in exp.bullets.all():
            parts.append(bullet.text)
            parts.append(" ".join(bullet.keywords))
    for cred in profile.credentials.all():
        parts.append(f"{cred.name} {cred.details}")
    return " ".join(parts).lower()


def _location_matches(text: str, profile: Profile) -> bool:
    text = text.lower()
    places = set()
    for target in profile.target_locations + profile.work_authorizations:
        key = target.lower()
        if key == "remote":  # remote roles are handled separately
            continue
        places.update(REGION_ALIASES.get(key, [key]))
    return any(re.search(rf"\b{re.escape(p)}\b", text) for p in places)


def required_years(text: str) -> int | None:
    """The largest minimum years of experience the post asks for, if any."""
    found = []
    for sentence in _sentences(text):
        low = sentence.lower()
        if "experience" not in low and "years" not in low:
            continue
        for m in re.finditer(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|–|to)?\s*(?:\d{1,2})?\s*\+?\s*years?", low):
            if re.search(SOFT_WORDS, low):
                continue
            found.append(int(m.group(1)))
    return max(found) if found else None


def check_rules(profile: Profile, title: str, location: str, text: str) -> FitResult:
    full = f"{title}\n{location}\n{text}"
    low = full.lower()
    blockers: list[str] = []
    concerns: list[str] = []
    strengths: list[str] = []

    # 1. Required years of experience.
    years = float(profile.years_experience)
    req = required_years(text)
    if req is not None:
        if req - years >= 2:
            blockers.append(f"Asks for {req}+ years of experience; the profile has {years:g}.")
        elif req > years:
            concerns.append(f"Asks for {req}+ years; the profile has {years:g} (close, worth a try).")
        else:
            strengths.append(f"Meets the {req}+ years of experience requirement.")

    # 2. Visa / sponsorship / right to work.
    loc_is_authorized = any(a.lower() in low for a in profile.work_authorizations)
    if profile.needs_sponsorship_abroad and not loc_is_authorized:
        for pattern in SPONSORSHIP_BLOCKERS:
            m = re.search(pattern, low)
            if m:
                blockers.append(f'Visa / right to work: the post says "{m.group(0)}", and the profile needs sponsorship.')
                break

    # 3. Location.
    is_remote = bool(re.search(r"\bremote\b|work from home|wfh|fully distributed", low))
    restricted = re.search(REMOTE_RESTRICTED, low)
    local_only = next((m for p in LOCAL_ONLY if (m := re.search(p, low))), None)
    in_targets = _location_matches(f"{title} {location}", profile) or (
        not location and _location_matches(text[:600], profile)
    )
    if restricted:
        blockers.append(f'Remote only within a region outside the profile: "{restricted.group(0)}".')
    elif local_only and not in_targets:
        blockers.append(f'Location: the post says "{local_only.group(0)}" and it is outside the target regions.')
    elif local_only and not loc_is_authorized and profile.needs_sponsorship_abroad:
        concerns.append(f'The post says "{local_only.group(0)}"; check whether relocating candidates are considered.')
    if in_targets:
        strengths.append("Location is in a target region.")
    elif is_remote and not restricted:
        strengths.append("Remote role.")
    elif location and not local_only:
        concerns.append(f"Location ({location}) is outside the target regions.")

    # 4. Languages.
    have_langs = {lang.name.lower() for lang in profile.languages.all()}
    for sentence in _sentences(full):
        s = sentence.lower()
        for lang in LANGUAGES:
            if lang.lower() in have_langs or not re.search(rf"\b{lang.lower()}\b", s):
                continue
            if re.search(SOFT_WORDS, s):
                concerns.append(f"{lang} is listed as a plus; the profile does not have it.")
            elif re.search(STRONG_WORDS, s) or re.search(r"speak|language", s):
                blockers.append(f"{lang} is required; the profile does not list it.")
    # 5. Certifications.
    certs = {c.name.lower() for c in profile.credentials.filter(kind="certification")}
    trainings = {c.name.lower() for c in profile.credentials.exclude(kind="certification")}
    for sentence in _sentences(full):
        s = sentence.lower()
        for name, pattern in CERTIFICATIONS.items():
            if not re.search(pattern, s):
                continue
            key = name.split()[0].lower()
            if any(key in c for c in certs):
                strengths.append(f"Holds the {name} asked for.")
                continue
            if any(key in t for t in trainings):
                concerns.append(f"{name}: the profile has training, not the certification itself.")
                continue
            if re.search(SOFT_WORDS, s):
                concerns.append(f"{name} is a plus; not in the profile.")
            elif re.search(STRONG_WORDS, s):
                label = name if "certification" in name.lower() else f"{name} certification"
                blockers.append(f"{label} is required; not in the profile.")
            else:
                concerns.append(f"{name} is mentioned; not in the profile.")

    # 6. Degree level.
    if re.search(r"(?:master'?s|msc|m\.sc|phd|doctorate)[^.\n]{0,60}(?:required|must|mandatory)", low):
        concerns.append("Asks for a master's degree or higher; the profile has a B.Sc.")

    # Skill overlap.
    corpus = _profile_corpus(profile)
    asked, matched, missing = [], [], []
    for name, pattern in SKILL_TERMS.items():
        if re.search(pattern, low):
            asked.append(name)
            (matched if re.search(pattern, corpus) else missing).append(name)
    score = round(100 * len(matched) / len(asked)) if asked else 50
    if matched:
        strengths.append("Skills that match: " + ", ".join(matched[:12]) + ".")

    blockers = list(dict.fromkeys(blockers))
    concerns = list(dict.fromkeys(concerns))
    verdict = decide(score, blockers, concerns)
    return FitResult(
        verdict=verdict,
        score=score,
        hard_blockers=blockers,
        concerns=concerns,
        strengths=strengths,
        missing_skills=missing,
        summary=_summary(verdict, score, blockers, concerns),
    )


def decide(score: int, blockers: list[str], concerns: list[str]) -> str:
    if blockers or score < 25:
        return SKIP
    if score >= 55 and len(concerns) <= 2:
        return APPLY
    return LONG_SHOT


def _summary(verdict: str, score: int, blockers: list[str], concerns: list[str]) -> str:
    if verdict == SKIP and blockers:
        return f"Skip: {len(blockers)} hard blocker(s). " + blockers[0]
    if verdict == SKIP:
        return f"Skip: low skill match ({score}%)."
    if verdict == APPLY:
        return f"Apply: good skill match ({score}%) and no hard blockers."
    return f"Long shot: skill match {score}% with {len(concerns)} concern(s)."


FIT_SCHEMA = {
    "type": "object",
    "properties": {
        "verdict": {"type": "string", "enum": [APPLY, LONG_SHOT, SKIP]},
        "score": {"type": "integer", "description": "0-100 estimate of how well the profile matches"},
        "hard_blockers": {"type": "array", "items": {"type": "string"}},
        "concerns": {"type": "array", "items": {"type": "string"}},
        "strengths": {"type": "array", "items": {"type": "string"}},
        "missing_skills": {"type": "array", "items": {"type": "string"}},
        "summary": {"type": "string"},
    },
    "required": ["verdict", "score", "hard_blockers", "concerns", "strengths", "missing_skills", "summary"],
    "additionalProperties": False,
}

FIT_SYSTEM = """You assess how well a candidate fits a job post, for the candidate herself.
Be honest and specific; she uses this to decide where to spend her time.

Check hard blockers first: location and relocation, visa / sponsorship / right to work,
required years of experience, mandatory languages, mandatory certifications or degrees.
A hard blocker is something the post states as mandatory that the profile clearly lacks.
Nice-to-haves are concerns, not blockers.

Verdict: "skip" if there is any hard blocker or the match is poor; "apply" if the match
is good with no blockers; otherwise "long_shot".

Use only facts in the profile. Items marked [UNCONFIRMED] are uncertain: mention when a
verdict depends on one. Keep each list item to one short sentence. The summary is two
sentences at most."""


def check_with_llm(profile: Profile, title: str, company: str, location: str, text: str) -> dict:
    prompt = (
        f"<profile>\n{profile_as_text(profile)}\n</profile>\n\n"
        f"<job>\nTitle: {title}\nCompany: {company}\nLocation: {location}\n\n{text}\n</job>"
    )
    data = llm.structured_call(FIT_SYSTEM, prompt, FIT_SCHEMA)
    data["score"] = max(0, min(100, int(data.get("score", 0))))
    return data


def run_fit_check(profile: Profile, title: str, company: str, location: str, text: str) -> FitResult:
    """Rules first; then, if available, merge the LLM's assessment on top."""
    result = check_rules(profile, title, location, text)
    if not llm.is_enabled():
        return result
    try:
        data = check_with_llm(profile, title, company, location, text)
    except llm.LLMUnavailable as exc:
        result.llm_error = str(exc)
        return result

    rule_blockers = result.hard_blockers
    result.method = "llm"
    result.score = data["score"]
    result.hard_blockers = list(dict.fromkeys(rule_blockers + data["hard_blockers"]))
    result.concerns = list(dict.fromkeys(data["concerns"] + result.concerns))
    result.strengths = data["strengths"] or result.strengths
    result.missing_skills = data["missing_skills"] or result.missing_skills
    # The rules' blockers always win: the LLM cannot talk the verdict out of one.
    result.verdict = SKIP if rule_blockers else data["verdict"]
    result.summary = data["summary"] if not rule_blockers else _summary(SKIP, result.score, result.hard_blockers, [])
    return result
