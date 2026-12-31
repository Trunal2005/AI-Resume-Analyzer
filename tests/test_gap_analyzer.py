from datetime import date
import unittest

from analyzer.gap_analyzer import (
    analyze_employment_timeline,
    parse_timeline_entries,
)


class GapAnalyzerTests(unittest.TestCase):
    """Unit tests for Employment Gap & Overlap Timeline Explainer (Issue #205)."""

    def test_empty_inputs_handled_safely(self):
        for empty in ("", "   ", None, []):
            result = analyze_employment_timeline(empty)
            self.assertEqual(result["roles"], [])
            self.assertEqual(result["gaps"], [])
            self.assertEqual(result["overlaps"], [])
            self.assertFalse(result["has_unexplained_gaps"])
            self.assertFalse(result["has_overlaps"])
            self.assertTrue(len(result["tips"]) >= 1)

    def test_continuous_timeline_and_short_gap_not_flagged(self):
        # 3-month gap (Mar 2021 -> Jun 2021) should NOT be flagged (>3 months rule)
        # Same-month transition (Jun 2022 -> Jun 2022) is neither gap nor overlap
        entries = [
            {"title": "Junior Developer", "start": "Jan 2020", "end": "Mar 2021"},
            {"title": "Software Engineer", "start": "Jun 2021", "end": "Jun 2022"},
            {"title": "Senior Engineer", "start": "Jun 2022", "end": "Present"},
        ]
        result = analyze_employment_timeline(entries, reference_date=date(2025, 1, 15))
        self.assertEqual(len(result["roles"]), 3)
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["overlaps"], [])
        self.assertFalse(result["has_unexplained_gaps"])
        self.assertFalse(result["has_overlaps"])
        self.assertEqual(result["roles"][-1]["end_date"], "Present")

    def test_unexplained_gap_over_three_months_detected_with_constructive_tip(self):
        resume = """
        Experience
        Software Engineer | Acme Corp | Jan 2019 - Dec 2020
        Backend Developer | Beta Inc | Aug 2021 - Dec 2023
        """
        result = analyze_employment_timeline(resume)
        self.assertTrue(result["has_unexplained_gaps"])
        self.assertEqual(len(result["gaps"]), 1)
        gap = result["gaps"][0]
        self.assertEqual(gap["duration_months"], 8)
        self.assertFalse(gap["explained"])
        self.assertEqual(gap["start_date"], "Dec 2020")
        self.assertEqual(gap["end_date"], "Aug 2021")
        self.assertIn("constructive", gap["tip"].lower() + " " + result["summary"].lower())

    def test_explained_career_break_is_recognized(self):
        resume = """
        Work Experience
        Product Analyst | Alpha Co | Jan 2019 - Jan 2021
        Took a 10-month sabbatical for caregiving and independent upskilling.
        Product Manager | Gamma Co | Nov 2021 - Mar 2024
        """
        result = analyze_employment_timeline(resume)
        self.assertEqual(len(result["gaps"]), 1)
        gap = result["gaps"][0]
        self.assertTrue(gap["explained"])
        self.assertFalse(result["has_unexplained_gaps"])
        self.assertEqual(gap["explanation_hint"], "sabbatical")
        self.assertIn("Career Break", gap["tip"])

    def test_overlapping_internship_and_part_time_roles_detected(self):
        resume = """
        Experience
        Software Engineering Intern | StartupX | May 2022 - Oct 2022
        Teaching Assistant (Part-Time) | State University | Aug 2022 - Dec 2022
        """
        result = analyze_employment_timeline(resume)
        self.assertTrue(result["has_overlaps"])
        self.assertEqual(len(result["overlaps"]), 1)
        overlap = result["overlaps"][0]
        self.assertEqual(overlap["duration_months"], 2)
        self.assertEqual(overlap["overlap_start"], "Aug 2022")
        self.assertEqual(overlap["overlap_end"], "Oct 2022")
        self.assertIn("Part-Time", overlap["tip"])

    def test_concurrent_long_role_prevents_false_gap(self):
        entries = [
            {"title": "Freelance Consultant", "start": "2020-01", "end": "2023-06"},
            {"title": "Summer Intern", "start": "2021-06", "end": "2021-08"},
            {"title": "Full-Time Engineer", "start": "2023-06", "end": "2024-12"},
        ]
        result = analyze_employment_timeline(entries)
        self.assertEqual(result["gaps"], [])
        self.assertTrue(result["has_overlaps"])

    def test_education_section_ignored_when_experience_section_present(self):
        resume = """
        Education
        B.S. Computer Science | Tech University | Sep 2016 - May 2020

        Work Experience
        Developer | CloudCo | Jun 2020 - Jul 2022
        Senior Developer | CloudCo | Jul 2022 - Current
        """
        parsed = parse_timeline_entries(resume, reference_date=date(2025, 2, 1))
        self.assertEqual(len(parsed), 2)
        result = analyze_employment_timeline(resume, reference_date=date(2025, 2, 1))
        self.assertEqual(result["gaps"], [])
        self.assertEqual(result["overlaps"], [])


if __name__ == "__main__":
    unittest.main()
