from django.test import TestCase, override_settings
from django.urls import reverse

from jobs import regions
from jobs.models import Job
from jobs.services import fitcheck

from .factories import make_profile

JORDAN_JOB = """ERP Support Specialist
Location: Amman, Jordan
3+ years of experience supporting ERP systems and SQL. Must be authorized to work in Jordan."""


class DetectRegionTests(TestCase):
    def test_detects_each_region(self):
        self.assertEqual(regions.detect("Dubai, United Arab Emirates"), regions.UAE)
        self.assertEqual(regions.detect("Abu Dhabi"), regions.UAE)
        self.assertEqual(regions.detect("Amsterdam, Netherlands (hybrid)"), regions.EUROPE)
        self.assertEqual(regions.detect("Amman"), regions.JORDAN)
        self.assertEqual(regions.detect("Remote"), regions.OTHER)
        self.assertEqual(regions.detect("Toronto, Canada"), regions.OTHER)

    def test_falls_back_to_post_text(self):
        self.assertEqual(regions.detect("", "Our team in Berlin is hiring"), regions.EUROPE)

    def test_short_codes_do_not_match_inside_words(self):
        self.assertEqual(regions.detect("Houston, USA"), regions.OTHER)


@override_settings(LLM_ENABLED=False)
class RegionFitCheckTests(TestCase):
    def setUp(self):
        self.profile = make_profile()

    def test_no_visa_blocker_in_jordan(self):
        result = fitcheck.run_fit_check(self.profile, "", "", "Amman, Jordan", JORDAN_JOB)
        self.assertEqual(result.hard_blockers, [])
        self.assertTrue(any("Jordan" in s for s in result.strengths))

    def test_visa_blocker_in_uae_when_no_sponsorship(self):
        text = "Support engineer in Dubai. 2+ years of SQL. We do not offer visa sponsorship."
        result = fitcheck.run_fit_check(self.profile, "", "", "Dubai", text)
        self.assertEqual(result.verdict, fitcheck.SKIP)

    def test_region_preferences_are_loaded(self):
        jordan = self.profile.region_preference(regions.JORDAN)
        self.assertFalse(jordan.needs_visa)
        self.assertEqual(jordan.salary_display, "850 JOD per month")
        self.assertIn("AED", self.profile.region_preference(regions.UAE).salary_display)


@override_settings(LLM_ENABLED=False)
class TrackerRegionTabsTests(TestCase):
    def setUp(self):
        make_profile()
        self.client.post(reverse("job_new"), {"description": JORDAN_JOB, "title": "ERP Support", "company": "A"})
        self.client.post(reverse("job_new"), {"description": "Support role", "title": "Ops", "company": "B", "location": "Dubai"})

    def test_jobs_get_a_region_and_tabs_filter(self):
        self.assertEqual(Job.objects.get(company="A").region, regions.JORDAN)
        self.assertEqual(Job.objects.get(company="B").region, regions.UAE)
        page = self.client.get(reverse("job_list") + "?region=jordan")
        self.assertContains(page, "ERP Support")
        self.assertNotContains(page, ">Ops<")
        self.assertContains(page, "850 JOD per month")
