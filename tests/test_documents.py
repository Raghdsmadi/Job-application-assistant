import io
from unittest import mock

from django.test import TestCase, override_settings
from docx import Document

from jobs.services import cover_letter, cv_docx, tailoring

from .factories import GOOD_JOB, make_profile


def docx_text(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for cell in table._cells:
            parts.extend(p.text for p in cell.paragraphs)
    return "\n".join(parts)


@override_settings(LLM_ENABLED=False)
class TailoringTests(TestCase):
    def setUp(self):
        self.profile = make_profile()

    def test_only_profile_bullets_are_used(self):
        cv = tailoring.tailor(self.profile, "Application Support Engineer", GOOD_JOB, max_bullets=4)
        profile_bullets = {b.text for e in self.profile.experiences.all() for b in e.bullets.all()}
        used = [b.text for e in cv.experiences for b in e.bullets]
        self.assertTrue(set(used) <= profile_bullets)
        self.assertEqual(len(cv.experiences[0].bullets), 4)

    def test_most_relevant_bullet_first(self):
        cv = tailoring.tailor(self.profile, "Support", GOOD_JOB)
        self.assertIn("SLAs", cv.experiences[0].bullets[0].text)

    def test_unconfirmed_bullets_are_excluded(self):
        bullet = self.profile.experiences.first().bullets.first()
        bullet.confirmed = False
        bullet.save()
        cv = tailoring.tailor(self.profile, "x", GOOD_JOB, max_bullets=20)
        self.assertNotIn(bullet, cv.experiences[0].bullets)
        self.assertTrue(cv.to_confirm)

    @override_settings(LLM_ENABLED=True)
    def test_llm_bullet_ids_are_validated(self):
        real = self.profile.experiences.first().bullets.all()[1]
        fake = {"summary": "Short summary.", "bullet_ids": [f"b{real.id}", "b999999"], "summary_claims_to_check": []}
        with mock.patch("jobs.services.llm.structured_call", return_value=fake):
            cv = tailoring.tailor(self.profile, "x", GOOD_JOB)
        self.assertEqual([b.id for b in cv.experiences[0].bullets], [real.id])
        self.assertEqual(cv.summary, "Short summary.")
        self.assertTrue(any("summary" in item.lower() for item in cv.to_confirm))


@override_settings(LLM_ENABLED=False)
class DocxTests(TestCase):
    def setUp(self):
        self.profile = make_profile()
        self.cv = tailoring.tailor(self.profile, "Application Support Engineer", GOOD_JOB)

    def test_both_templates_render(self):
        for template in cv_docx.TEMPLATES:
            with self.subTest(template=template):
                data = cv_docx.build_cv(self.cv, template, fit_one_page=False)
                text = docx_text(data)
                self.assertIn(self.profile.full_name, text)
                self.assertIn("E3 Corp", text)

    def test_two_column_uses_brand_fonts_and_links(self):
        data = cv_docx.build_cv(self.cv, "two_column", fit_one_page=False)
        doc = Document(io.BytesIO(data))
        fonts = {r.font.name for p in doc.paragraphs for r in p.runs}
        self.assertIn("Verdana", fonts)
        rels = [r.target_ref for r in doc.part.rels.values() if "hyperlink" in r.reltype]
        self.assertIn(self.profile.linkedin_url, rels)

    def test_fits_on_one_page_when_libreoffice_is_available(self):
        data = cv_docx.build_cv(self.cv, "two_column")
        pages = cv_docx.page_count(data)
        if pages is None:
            self.skipTest("LibreOffice not installed")
        self.assertEqual(pages, 1)

    def test_template_cover_letter_uses_profile_facts_only(self):
        letter = cover_letter.draft(self.cv, "Application Support Engineer", "Gulf Logistics Group", GOOD_JOB)
        self.assertIn("Gulf Logistics Group", letter.body)
        self.assertIn(self.profile.full_name, letter.body)
        self.assertIn("[", letter.body)  # placeholder for her own motivation
        self.assertTrue(letter.to_confirm)
        self.assertTrue(cover_letter.build_docx(letter, self.profile).startswith(b"PK"))
