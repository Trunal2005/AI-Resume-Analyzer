import unittest

from analyzer.acronym_normalizer import (
    are_terms_equivalent,
    expand_equivalents,
    find_term_in_text,
    match_keywords_with_normalization,
    normalize_term,
    normalize_text_terms,
)
from analyzer.keyword_analyzer import analyze_keywords


class AcronymNormalizerTests(unittest.TestCase):
    """Unit tests for Industry Keyword Synonym & Acronym Normalizer (Issue #204)."""

    def test_empty_inputs_handled_safely(self):
        self.assertEqual(normalize_term(""), "")
        self.assertEqual(normalize_term(None), "")
        self.assertEqual(expand_equivalents(""), [])
        self.assertFalse(are_terms_equivalent("", "ML"))
        self.assertIsNone(find_term_in_text("ML", ""))
        self.assertEqual(normalize_text_terms("")["canonical_terms"], [])

    def test_bidirectional_acronym_and_regional_normalization(self):
        self.assertEqual(normalize_term("ML"), "Machine Learning")
        self.assertEqual(normalize_term("Machine Learning"), "Machine Learning")
        self.assertEqual(normalize_term("Continuous Integration"), "CI/CD")
        self.assertEqual(normalize_term("k8s"), "Kubernetes")
        self.assertEqual(normalize_term("optimisation"), "optimization")
        self.assertEqual(normalize_term("front-end"), "frontend")

        self.assertTrue(are_terms_equivalent("ML", "Machine Learning"))
        self.assertTrue(are_terms_equivalent("CI/CD", "Continuous Deployment"))
        self.assertTrue(are_terms_equivalent("visualisation", "visualization"))
        self.assertFalse(are_terms_equivalent("ML", "Kubernetes"))

        ml_variants = expand_equivalents("Machine Learning")
        self.assertIn("ML", ml_variants)
        self.assertIn("Machine Learning", ml_variants)

    def test_context_safe_matching_avoids_false_positives(self):
        # Non-technical contexts must NOT trigger ML, PM, or CV
        lab_text = "Prepared 100 ml buffer solution and met at 3 pm to review my CV."
        self.assertIsNone(find_term_in_text("Machine Learning", lab_text))
        self.assertIsNone(find_term_in_text("Product Management", lab_text))
        self.assertIsNone(find_term_in_text("Computer Vision", lab_text))

        # Genuine technical contexts DO match
        tech_text = "Built ML and CV pipelines using Continuous Integration and K8s."
        self.assertEqual(find_term_in_text("Machine Learning", tech_text), "ML")
        self.assertEqual(find_term_in_text("Computer Vision", tech_text), "CV")
        self.assertEqual(find_term_in_text("CI/CD", tech_text), "Continuous Integration")
        self.assertEqual(find_term_in_text("Kubernetes", tech_text), "K8s")

    def test_match_keywords_with_normalization_tracks_synonym_matches(self):
        resume = "Experience with ML models, K8s orchestration, and backend optimisation."
        result = match_keywords_with_normalization(
            ["Machine Learning", "Kubernetes", "optimization", "Terraform"],
            resume,
        )
        self.assertEqual(result["matched"], ["Machine Learning", "Kubernetes", "optimization"])
        self.assertEqual(result["missing"], ["Terraform"])
        self.assertEqual(result["match_percentage"], 75)
        self.assertEqual(len(result["synonym_matches"]), 3)

    def test_keyword_analyzer_integration_matches_acronyms_and_synonyms(self):
        resume = "Skills: ML, K8s, Continuous Integration, optimisation."
        jd = "Looking for Machine Learning, Kubernetes, CI/CD, optimization and optimization."
        analysis = analyze_keywords(resume, jd)
        matched_names = {item["keyword"] for item in analysis["job_match"]["matched"]}
        self.assertIn("Machine Learning", matched_names)
        self.assertIn("Kubernetes", matched_names)
        self.assertIn("CI/CD", matched_names)
        self.assertIn("optimization", matched_names)


if __name__ == "__main__":
    unittest.main()
