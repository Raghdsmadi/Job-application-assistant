import json
from pathlib import Path

from django.conf import settings

from profiles.management.commands.seed_profile import load_profile


def make_profile():
    data = json.loads((Path(settings.BASE_DIR) / "data/profile_seed.example.json").read_text(encoding="utf-8"))
    return load_profile(data)


GOOD_JOB = """Application Support Engineer (ERP)
Company: Gulf Logistics Group
Location: Dubai, United Arab Emirates
Requirements:
- 3+ years of experience in application support for ERP or EAM systems
- Strong SQL skills and experience troubleshooting REST and SOAP integrations
- Experience with ticketing, SLAs and root cause analysis
- Python scripting for automation is a plus
Visa sponsorship provided."""

GERMAN_JOB = """IT Systems Administrator
Location: Berlin, Germany
Requirements: 5+ years of experience with Windows and Linux servers and Active Directory.
Fluent German (C1) is required. We cannot offer visa sponsorship."""

US_ONLY_JOB = """Senior Salesforce Architect - Remote (US only)
8+ years of experience with Salesforce. Salesforce certification required."""
