"""Jobs: one record per job post, carrying its fit check, generated documents and tracker status."""

from django.db import models

from . import regions


class Job(models.Model):
    class Status(models.TextChoices):
        SAVED = "saved", "Saved"
        APPLIED = "applied", "Applied"
        INTERVIEW = "interview", "Interview"
        REJECTED = "rejected", "Rejected"
        OFFER = "offer", "Offer"

    class Verdict(models.TextChoices):
        APPLY = "apply", "Apply"
        LONG_SHOT = "long_shot", "Long shot"
        SKIP = "skip", "Skip"

    title = models.CharField(max_length=200)
    company = models.CharField(max_length=200)
    location = models.CharField(max_length=200, blank=True)
    region = models.CharField(max_length=20, choices=regions.CHOICES, default=regions.OTHER)
    url = models.URLField(max_length=500, blank=True)
    description = models.TextField(help_text="The full job post text.")

    source = models.CharField(max_length=20, default="manual", help_text="manual, or the job source it came from")
    external_id = models.CharField(max_length=200, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    salary = models.CharField(max_length=120, blank=True)
    is_new = models.BooleanField(default=False, help_text="Found automatically and not opened yet.")

    verdict = models.CharField(max_length=20, choices=Verdict.choices, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SAVED)
    date_applied = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["source", "external_id"],
                condition=~models.Q(external_id=""),
                name="unique_external_job",
            )
        ]

    def __str__(self):
        return f"{self.title} at {self.company}"

    @property
    def latest_fit_check(self):
        return self.fit_checks.order_by("-created_at").first()

    @property
    def cv_version(self):
        doc = self.documents.filter(kind=GeneratedDocument.Kind.CV).order_by("-created_at").first()
        return doc.filename if doc else ""


class FitCheck(models.Model):
    class Method(models.TextChoices):
        RULES = "rules", "Rules only"
        LLM = "llm", "Rules + LLM"

    job = models.ForeignKey(Job, related_name="fit_checks", on_delete=models.CASCADE)
    verdict = models.CharField(max_length=20, choices=Job.Verdict.choices)
    method = models.CharField(max_length=10, choices=Method.choices)
    score = models.PositiveIntegerField(help_text="0-100 skill match estimate.")
    hard_blockers = models.JSONField(default=list)
    concerns = models.JSONField(default=list)
    strengths = models.JSONField(default=list)
    missing_skills = models.JSONField(default=list)
    summary = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_verdict_display()} ({self.score})"


class GeneratedDocument(models.Model):
    class Kind(models.TextChoices):
        CV = "cv", "CV"
        COVER_LETTER = "cover_letter", "Cover letter"

    job = models.ForeignKey(Job, related_name="documents", on_delete=models.CASCADE)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    template = models.CharField(max_length=30, blank=True)
    file = models.FileField(upload_to="generated/")
    text = models.TextField(blank=True, help_text="Plain-text copy (cover letters).")
    to_confirm = models.JSONField(
        default=list, help_text="Claims or items the owner must check before sending."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def filename(self):
        return self.file.name.rsplit("/", 1)[-1]

    def __str__(self):
        return self.filename


class SearchQuery(models.Model):
    """What the daily job search looks for in each region."""

    region = models.CharField(max_length=20, choices=regions.CHOICES)
    keywords = models.CharField(
        max_length=300, help_text="Comma-separated job titles or skills, e.g. application support, ERP consultant"
    )
    location = models.CharField(max_length=120, blank=True, help_text="City or country passed to the source")
    enabled = models.BooleanField(default=True)

    class Meta:
        ordering = ["region", "id"]
        verbose_name_plural = "search queries"

    def __str__(self):
        return f"{self.get_region_display()}: {self.keywords}"


class DiscoveryRun(models.Model):
    """One run of the automatic search, for the history shown in the app."""

    started_at = models.DateTimeField(auto_now_add=True)
    found = models.PositiveIntegerField(default=0)
    added = models.PositiveIntegerField(default=0)
    matches = models.PositiveIntegerField(default=0)
    errors = models.JSONField(default=list)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.started_at:%Y-%m-%d %H:%M}: {self.added} new, {self.matches} matches"
