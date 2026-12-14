from django.test import TestCase, override_settings

from jobs.services import fitcheck

from .factories import GERMAN_JOB, GOOD_JOB, US_ONLY_JOB, make_profile


@override_settings(LLM_ENABLED=False)
class RulesFitCheckTests(TestCase):
    def setUp(self):
        self.profile = make_profile()

    def check(self, text, title="", location=""):
        return fitcheck.run_fit_check(self.profile, title, "", location, text)

    def test_good_match_is_apply(self):
        result = self.check(GOOD_JOB, location="Dubai, UAE")
        self.assertEqual(result.verdict, fitcheck.APPLY)
        self.assertEqual(result.hard_blockers, [])
        self.assertGreaterEqual(result.score, 55)

    def test_language_and_sponsorship_are_hard_blockers(self):
        result = self.check(GERMAN_JOB, location="Berlin, Germany")
        self.assertEqual(result.verdict, fitcheck.SKIP)
        text = " ".join(result.hard_blockers)
        self.assertIn("German", text)
        self.assertIn("sponsorship", text)

    def test_years_region_and_certification_blockers(self):
        result = self.check(US_ONLY_JOB)
        self.assertEqual(result.verdict, fitcheck.SKIP)
        text = " ".join(result.hard_blockers)
        self.assertIn("8+ years", text)
        self.assertIn("US only", text.replace("us only", "US only"))
        self.assertIn("Salesforce certification", text)

    def test_nice_to_have_language_is_only_a_concern(self):
        result = self.check("Support analyst. 2+ years of experience with SQL. French is a plus.")
        self.assertEqual(result.hard_blockers, [])
        self.assertTrue(any("French" in c for c in result.concerns))

    def test_training_is_not_treated_as_the_certification(self):
        result = self.check("Network engineer. CCNA certification is required.")
        self.assertEqual(result.hard_blockers, [])
        self.assertTrue(any("training, not the certification" in c for c in result.concerns))

    def test_required_years_parsing(self):
        self.assertEqual(fitcheck.required_years("At least 5 years of experience in IT."), 5)
        self.assertEqual(fitcheck.required_years("3-5 years experience with SQL."), 3)
        self.assertIsNone(fitcheck.required_years("Great team, flexible hours."))


@override_settings(LLM_ENABLED=True)
class LLMMergeTests(TestCase):
    def setUp(self):
        self.profile = make_profile()

    def test_llm_cannot_remove_a_rule_blocker(self):
        fake = {
            "verdict": "apply", "score": 90, "hard_blockers": [], "concerns": [],
            "strengths": ["Strong support background"], "missing_skills": [], "summary": "Looks good.",
        }
        from unittest import mock

        with mock.patch.object(fitcheck, "check_with_llm", return_value=fake):
            result = fitcheck.run_fit_check(self.profile, "", "", "Berlin, Germany", GERMAN_JOB)
        self.assertEqual(result.method, "llm")
        self.assertEqual(result.verdict, fitcheck.SKIP)
        self.assertTrue(result.hard_blockers)

    def test_falls_back_to_rules_when_llm_fails(self):
        from unittest import mock

        from jobs.services import llm

        with mock.patch.object(fitcheck, "check_with_llm", side_effect=llm.LLMUnavailable("no key")):
            result = fitcheck.run_fit_check(self.profile, "", "", "Dubai", GOOD_JOB)
        self.assertEqual(result.method, "rules")
        self.assertEqual(result.llm_error, "no key")
