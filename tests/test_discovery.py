from datetime import timedelta
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from jobs import regions
from jobs.models import DiscoveryRun, Job, SearchQuery
from jobs.services import discovery
from jobs.sources import JobLead
from jobs.sources.adzuna import Adzuna
from jobs.sources.arbeitnow import Arbeitnow
from jobs.sources.base import SourceError, strip_html
from jobs.sources.jooble import Jooble
from jobs.sources.remotive import Remotive

from .factories import make_profile

GOOD = "3+ years of application support for ERP systems, SQL, REST APIs, ticketing and SLAs. Visa sponsorship provided."


class FakeSource:
    name, label, regions = "fake", "Fake", (regions.UAE, regions.EUROPE, regions.OTHER)

    def __init__(self, leads=None, error=None):
        self.leads, self.error = leads or [], error

    def is_configured(self):
        return True

    def search(self, keywords, location, region, limit=50):
        if self.error:
            raise SourceError(self.error)
        return [lead for lead in self.leads if region == regions.UAE]


def lead(ext_id, title="Application Support Engineer", location="Dubai", days_old=1, text=GOOD):
    return JobLead("fake", ext_id, title, "Acme", location, f"https://example.com/{ext_id}", text,
                   posted_at=timezone.now() - timedelta(days=days_old))


@override_settings(LLM_ENABLED=False)
class DiscoveryTests(TestCase):
    def setUp(self):
        make_profile()

    def run_with(self, source):
        with mock.patch.object(discovery, "enabled_sources", return_value=[source]):
            return discovery.run()

    def test_adds_new_jobs_fit_checks_them_and_skips_duplicates(self):
        source = FakeSource([lead("1"), lead("2", title="Senior Java Architect", text="10+ years of Java required.")])
        report = self.run_with(source)
        self.assertEqual(report.added, 2)
        self.assertEqual(report.matches, 1)
        job = Job.objects.get(external_id="1")
        self.assertTrue(job.is_new)
        self.assertEqual(job.region, regions.UAE)
        self.assertEqual(job.verdict, "apply")
        self.assertEqual(self.run_with(source).added, 0)  # second run: nothing new

    def test_old_posts_are_ignored(self):
        self.assertEqual(self.run_with(FakeSource([lead("old", days_old=60)])).added, 0)

    def test_source_errors_are_reported_not_raised(self):
        report = self.run_with(FakeSource(error="Fake: quota exceeded"))
        self.assertEqual(report.errors, ["Fake: quota exceeded"])
        self.assertEqual(DiscoveryRun.objects.count(), 1)

    def test_default_queries_cover_the_regions(self):
        discovery.ensure_default_queries()
        self.assertEqual(
            set(SearchQuery.objects.values_list("region", flat=True)), {regions.UAE, regions.EUROPE, regions.OTHER}
        )

    def test_new_matches_tab_and_opening_marks_seen(self):
        self.run_with(FakeSource([lead("1")]))
        page = self.client.get(reverse("job_list") + "?region=new")
        self.assertContains(page, "Application Support Engineer")
        self.assertContains(page, "New matches (1)")
        job = Job.objects.get()
        self.client.get(reverse("job_detail", args=[job.pk]))
        job.refresh_from_db()
        self.assertFalse(job.is_new)

    def test_find_jobs_button(self):
        with mock.patch.object(discovery, "enabled_sources", return_value=[FakeSource([lead("9")])]):
            resp = self.client.post(reverse("find_jobs"))
        self.assertRedirects(resp, reverse("job_list") + "?region=new")
        self.assertTrue(Job.objects.filter(external_id="9").exists())


class SourceParsingTests(TestCase):
    def test_strip_html(self):
        self.assertEqual(strip_html("<p>Hello&nbsp;<b>world</b></p><ul><li>SQL</li></ul>"), "Hello\xa0world\n• SQL")

    @override_settings(ADZUNA_APP_ID="id", ADZUNA_APP_KEY="key")
    def test_adzuna(self):
        payload = {"results": [{"id": "42", "title": "IT Support", "company": {"display_name": "ACME GmbH"},
                                "location": {"display_name": "Berlin"}, "redirect_url": "https://adzuna/x",
                                "description": "Support <b>SQL</b>", "created": "2026-12-10T10:00:00Z",
                                "salary_min": 50000, "salary_max": 60000}]}
        with mock.patch.object(Adzuna, "get_json", return_value=payload) as get:
            leads = Adzuna().search("application support, ERP", "Germany", regions.EUROPE)
        self.assertEqual(get.call_args.kwargs["params"]["what_or"], "application support  ERP")
        self.assertEqual(leads[0].company, "ACME GmbH")
        self.assertEqual(leads[0].salary, "50,000-60,000 EUR/year")
        self.assertEqual(leads[0].description, "Support SQL")

    @override_settings(JOOBLE_KEY_UAE="k")
    def test_jooble(self):
        payload = {"jobs": [{"id": 7, "title": "ERP <b>Consultant</b>", "company": "Gulf Co", "location": "Dubai",
                             "snippet": "Infor EAM", "link": "https://jooble/x", "updated": "2026-12-12T00:00:00"}]}
        with mock.patch.object(Jooble, "post_json", return_value=payload):
            leads = Jooble().search("ERP", "Dubai", regions.UAE)
        self.assertEqual((leads[0].title, leads[0].external_id), ("ERP Consultant", "7"))

    def test_jooble_without_key_is_disabled(self):
        self.assertFalse(Jooble().is_configured())

    def test_arbeitnow_filters_by_keyword(self):
        payload = {"data": [
            {"slug": "a", "title": "Application Support Engineer", "company_name": "X", "description": "SQL",
             "location": "Berlin", "remote": False, "url": "https://an/a", "tags": [], "created_at": 1765800000},
            {"slug": "b", "title": "Sales Manager", "company_name": "Y", "description": "sales", "location": "Munich",
             "remote": False, "url": "https://an/b", "tags": [], "created_at": 1765800000},
        ], "links": {"next": None}}
        with mock.patch.object(Arbeitnow, "get_json", return_value=payload):
            leads = Arbeitnow().search("application support", "", regions.EUROPE)
        self.assertEqual([l.external_id for l in leads], ["a"])

    def test_remotive_keeps_only_roles_open_to_her_location(self):
        payload = {"jobs": [
            {"id": 1, "title": "Support Engineer", "company_name": "A", "url": "u1", "description": "",
             "candidate_required_location": "Worldwide", "publication_date": "2026-12-10T00:00:00"},
            {"id": 2, "title": "Support Engineer", "company_name": "B", "url": "u2", "description": "",
             "candidate_required_location": "USA Only", "publication_date": "2026-12-10T00:00:00"},
        ]}
        with mock.patch.object(Remotive, "get_json", return_value=payload):
            leads = Remotive().search("support", "", regions.OTHER)
        self.assertEqual([l.external_id for l in leads], ["1"])


class ParseDateTests(TestCase):
    def test_naive_iso_string_becomes_aware(self):
        from jobs.sources.base import parse_date

        value = parse_date("2026-12-10T08:30:00")
        self.assertIsNotNone(value.tzinfo)
