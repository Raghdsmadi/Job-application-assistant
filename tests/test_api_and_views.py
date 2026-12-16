import shutil
import tempfile

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from jobs.models import GeneratedDocument, Job
from profiles.models import Fact, Profile

from .factories import GERMAN_JOB, GOOD_JOB, make_profile

MEDIA = tempfile.mkdtemp()


@override_settings(LLM_ENABLED=False, MEDIA_ROOT=MEDIA)
class ApiTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        make_profile()
        self.client = APIClient()
        self.client.force_authenticate(User.objects.create_user("owner"))

    def test_requires_auth(self):
        self.assertEqual(APIClient().get("/api/jobs/").status_code, 403)

    def test_create_job_runs_fit_check(self):
        resp = self.client.post("/api/jobs/", {"description": GERMAN_JOB, "location": "Berlin"}, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(resp.data["verdict"], "skip")
        self.assertTrue(resp.data["latest_fit_check"]["hard_blockers"])

    def test_requires_text_or_url(self):
        resp = self.client.post("/api/jobs/", {"title": "x"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_generate_documents_and_track(self):
        job = Job.objects.create(title="Support Engineer", company="Acme", description=GOOD_JOB)
        resp = self.client.post(f"/api/jobs/{job.id}/cv/", {"template": "classic"}, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        resp = self.client.post(f"/api/jobs/{job.id}/cover-letter/", {"kind": "email"}, format="json")
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertEqual(GeneratedDocument.objects.filter(job=job).count(), 2)

        resp = self.client.patch(f"/api/jobs/{job.id}/", {"status": "applied", "date_applied": "2026-12-14"}, format="json")
        self.assertEqual(resp.status_code, 200)
        job.refresh_from_db()
        self.assertEqual(job.status, "applied")
        self.assertTrue(self.client.get(f"/api/jobs/{job.id}/").data["cv_version"].endswith(".docx"))

    def test_profile_endpoint_lists_unconfirmed_items(self):
        Fact.objects.create(profile=Profile.get_active(), key="Salary", value="?", confirmed=False)
        resp = self.client.get("/api/profile/")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["results"][0]["unconfirmed"] if "results" in resp.data else resp.data[0]["unconfirmed"])


@override_settings(LLM_ENABLED=False, MEDIA_ROOT=MEDIA)
class ViewTests(TestCase):
    def setUp(self):
        make_profile()

    def test_intake_flow(self):
        resp = self.client.post(reverse("job_new"), {"description": GOOD_JOB, "location": "Dubai"})
        job = Job.objects.get()
        self.assertRedirects(resp, reverse("job_detail", args=[job.pk]))
        page = self.client.get(reverse("job_detail", args=[job.pk]))
        self.assertContains(page, "Apply")
        self.assertContains(self.client.get(reverse("job_list")), job.title)

    def test_pages_render(self):
        for name in ("job_list", "job_new", "profile_detail"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    @override_settings(REQUIRE_LOGIN=True)
    def test_login_required_when_enabled(self):
        resp = self.client.get(reverse("job_list"))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/admin/login/", resp["Location"])

    def test_status_update(self):
        job = Job.objects.create(title="T", company="C", description="text")
        resp = self.client.post(
            reverse("job_detail", args=[job.pk]),
            {"title": "T", "company": "C", "status": "interview", "location": "", "region": "other", "description": "text", "url": "", "notes": "Call on Monday"},
        )
        self.assertEqual(resp.status_code, 302)
        job.refresh_from_db()
        self.assertEqual(job.status, "interview")


@override_settings(LLM_ENABLED=False, MEDIA_ROOT=MEDIA, REQUIRE_LOGIN=True)
class PrivateDocumentTests(TestCase):
    def setUp(self):
        make_profile()
        self.job = Job.objects.create(title="Support", company="Acme", description=GOOD_JOB)
        from jobs.services import workflow

        self.doc = workflow.generate_cv(self.job, "classic")
        self.url = reverse("document_download", args=[self.doc.pk])

    def test_anonymous_and_non_staff_users_cannot_download(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(User.objects.create_user("someone"))
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_owner_can_download(self):
        self.client.force_login(User.objects.create_user("owner", is_staff=True))
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("attachment", resp["Content-Disposition"])
