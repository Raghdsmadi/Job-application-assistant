"""Load the candidate profile from a JSON file (replaces the existing profile)."""

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from profiles.models import (
    Credential,
    Experience,
    ExperienceBullet,
    Fact,
    Language,
    Profile,
    RegionPreference,
    SkillGroup,
)

DEFAULT_PATHS = ["data/profile_seed.json", "data/profile_seed.example.json"]


class Command(BaseCommand):
    help = "Seed the profile from data/profile_seed.json (falls back to the example file)."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", help="Path to a profile JSON file.")

    def handle(self, *args, **options):
        path = options["path"]
        if not path:
            path = next((p for p in DEFAULT_PATHS if (Path(settings.BASE_DIR) / p).exists()), None)
            if path is None:
                raise CommandError("No profile JSON found. Copy data/profile_seed.example.json to data/profile_seed.json.")
            path = Path(settings.BASE_DIR) / path
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        profile = load_profile(data)
        self.stdout.write(self.style.SUCCESS(f"Loaded profile for {profile.full_name} from {path}"))
        pending = profile.unconfirmed_facts()
        if pending:
            self.stdout.write(self.style.WARNING(f"{len(pending)} item(s) need confirmation:"))
            for item in pending:
                self.stdout.write(f"  - {item}")


@transaction.atomic
def load_profile(data: dict) -> Profile:
    Profile.objects.all().delete()
    nested = {k: data.pop(k, []) for k in ("skill_groups", "experiences", "credentials", "languages", "facts", "regions")}
    profile = Profile.objects.create(**data)
    for i, group in enumerate(nested["skill_groups"]):
        SkillGroup.objects.create(profile=profile, order=i, **group)
    for i, exp in enumerate(nested["experiences"]):
        bullets = exp.pop("bullets", [])
        experience = Experience.objects.create(profile=profile, order=i, **exp)
        for j, bullet in enumerate(bullets):
            ExperienceBullet.objects.create(experience=experience, order=j, **bullet)
    for i, cred in enumerate(nested["credentials"]):
        Credential.objects.create(profile=profile, order=i, **cred)
    for lang in nested["languages"]:
        Language.objects.create(profile=profile, **lang)
    for fact in nested["facts"]:
        Fact.objects.create(profile=profile, **fact)
    for pref in nested["regions"]:
        RegionPreference.objects.create(profile=profile, **pref)
    return profile
