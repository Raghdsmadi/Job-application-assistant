"""The candidate profile: the single source of truth for every generated document.

Nothing in a CV or cover letter may come from anywhere else. Each fact carries a
``confirmed`` flag: facts that were inferred or are uncertain stay unconfirmed and
are surfaced to the owner for review instead of being used silently.
"""

from django.db import models

from jobs.regions import CHOICES as REGION_CHOICES
from jobs.regions import label as region_label


class Profile(models.Model):
    full_name = models.CharField(max_length=120)
    headline = models.CharField(max_length=200)
    location = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=40, blank=True)
    linkedin_url = models.URLField(blank=True)
    github_url = models.URLField(blank=True)
    summary = models.TextField(help_text="Base professional summary, used as-is unless tailored.")

    # Facts used by the fit check's hard-blocker rules.
    years_experience = models.DecimalField(max_digits=4, decimal_places=1)
    open_to_relocation = models.BooleanField(default=True)
    target_locations = models.JSONField(
        default=list, help_text='Regions she is targeting, e.g. ["Europe", "Dubai", "Remote"].'
    )
    work_authorizations = models.JSONField(
        default=list, help_text='Countries where she may work without sponsorship, e.g. ["Jordan"].'
    )
    needs_sponsorship_abroad = models.BooleanField(default=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.full_name

    @classmethod
    def get_active(cls):
        """The app is single-user: the first profile is the active one."""
        return cls.objects.order_by("id").first()

    def unconfirmed_facts(self):
        """Every fact still waiting for the owner's confirmation, as readable strings."""
        items = []
        for related, label in (
            (self.regions, "Region"),
            (self.skill_groups, "Skill group"),
            (self.experiences, "Experience"),
            (self.credentials, "Education / certification"),
            (self.languages, "Language"),
            (self.facts, "Fact"),
        ):
            for obj in related.filter(confirmed=False):
                items.append(f"{label}: {obj}")
        for bullet in ExperienceBullet.objects.filter(experience__profile=self, confirmed=False):
            items.append(f"Experience bullet: {bullet.text[:90]}")
        return items

    def region_preference(self, region: str):
        return self.regions.filter(region=region).first()

    def all_skills(self):
        return [skill for group in self.skill_groups.all() for skill in group.skills]


class SkillGroup(models.Model):
    profile = models.ForeignKey(Profile, related_name="skill_groups", on_delete=models.CASCADE)
    name = models.CharField(max_length=80)
    skills = models.JSONField(default=list)
    order = models.PositiveIntegerField(default=0)
    confirmed = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class Experience(models.Model):
    profile = models.ForeignKey(Profile, related_name="experiences", on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    company = models.CharField(max_length=120)
    location = models.CharField(max_length=120, blank=True)
    start = models.CharField(max_length=20, help_text="As shown on the CV, e.g. 05/2023")
    end = models.CharField(max_length=20, default="Present")
    description = models.TextField(blank=True)
    order = models.PositiveIntegerField(default=0)
    confirmed = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.title}, {self.company}"


class ExperienceBullet(models.Model):
    experience = models.ForeignKey(Experience, related_name="bullets", on_delete=models.CASCADE)
    text = models.TextField()
    keywords = models.JSONField(default=list, blank=True, help_text="Extra terms used for tailoring.")
    order = models.PositiveIntegerField(default=0)
    confirmed = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.text[:80]


class Credential(models.Model):
    KIND_CHOICES = [("education", "Education"), ("certification", "Certification"), ("training", "Training")]

    profile = models.ForeignKey(Profile, related_name="credentials", on_delete=models.CASCADE)
    kind = models.CharField(max_length=20, choices=KIND_CHOICES)
    name = models.CharField(max_length=200)
    issuer = models.CharField(max_length=200, blank=True)
    date = models.CharField(max_length=20, blank=True)
    details = models.CharField(max_length=300, blank=True)
    order = models.PositiveIntegerField(default=0)
    confirmed = models.BooleanField(default=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class Language(models.Model):
    profile = models.ForeignKey(Profile, related_name="languages", on_delete=models.CASCADE)
    name = models.CharField(max_length=40)
    level = models.CharField(max_length=40, help_text="e.g. Native, Fluent, B1")
    confirmed = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.level})"


class Fact(models.Model):
    """Free-form facts the owner wants on record (work authorization, notice period, ...)."""

    profile = models.ForeignKey(Profile, related_name="facts", on_delete=models.CASCADE)
    key = models.CharField(max_length=80)
    value = models.TextField()
    confirmed = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.key}: {self.value}"


class RegionPreference(models.Model):
    """Per-region settings: whether a visa is needed and the salary she expects there."""

    PERIOD_CHOICES = [("month", "per month"), ("year", "per year")]

    profile = models.ForeignKey(Profile, related_name="regions", on_delete=models.CASCADE)
    region = models.CharField(max_length=20, choices=REGION_CHOICES)
    needs_visa = models.BooleanField(default=True)
    salary_min = models.DecimalField(max_digits=10, decimal_places=0, null=True, blank=True)
    salary_max = models.DecimalField(max_digits=10, decimal_places=0, null=True, blank=True)
    currency = models.CharField(max_length=10, blank=True)
    period = models.CharField(max_length=10, choices=PERIOD_CHOICES, default="month")
    notes = models.CharField(max_length=300, blank=True)
    confirmed = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["profile", "region"], name="one_preference_per_region")]

    def __str__(self):
        return f"{region_label(self.region)}: {self.salary_display}"

    @property
    def salary_display(self):
        if self.salary_min is None and self.salary_max is None:
            return "salary not set"
        low, high = self.salary_min, self.salary_max
        amount = f"{low:,.0f}" if high in (None, low) else f"{low or 0:,.0f}-{high:,.0f}"
        return f"{amount} {self.currency} {self.get_period_display()}".strip()
