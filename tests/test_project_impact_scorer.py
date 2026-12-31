import unittest

from analyzer.project_impact_scorer import (
    parse_project_entries,
    score_project_entry,
    score_projects,
)


class ProjectImpactScorerTests(unittest.TestCase):
    """Unit tests for GitHub / Project Bullet Impact & Tech-Stack Depth Scorer (Issue #206)."""

    def test_empty_inputs_handled_safely(self):
        for empty in ("", "   ", None, []):
            result = score_projects(empty)
            self.assertEqual(result["projects"], [])
            self.assertEqual(result["project_count"], 0)
            self.assertEqual(result["overall_score"], 0)
            self.assertTrue(len(result["recommendations"]) >= 1)

    def test_strong_project_with_problem_stack_and_metrics_scores_high(self):
        entry = {
            "title": "Distributed Rate Limiter (https://github.com/dev/rate-limiter)",
            "bullets": [
                "Built to prevent API abuse using a sliding-window caching architecture in Go, Redis, and Docker.",
                "Reduced p95 latency by 42% (<15ms overhead) and handled 10k+ req/s in load tests.",
            ],
        }
        result = score_project_entry(entry)
        self.assertGreaterEqual(result["score"], 75)
        self.assertEqual(result["rating"], "strong")
        self.assertEqual(result["github_url"], "https://github.com/dev/rate-limiter")
        self.assertTrue(result["signals"]["has_problem_statement"])
        self.assertIn("go", result["signals"]["technologies"])
        self.assertIn("redis", result["signals"]["technologies"])
        self.assertIn("docker", result["signals"]["technologies"])
        self.assertGreaterEqual(len(result["signals"]["metrics"]), 2)
        self.assertEqual(result["suggestions"], [])

    def test_vague_project_bullet_scores_low_with_actionable_tips(self):
        entry = {
            "title": "Portfolio Website",
            "bullets": ["Made a site using various technologies and modern tech stack."],
        }
        result = score_project_entry(entry)
        self.assertLess(result["score"], 45)
        self.assertEqual(result["rating"], "needs_detail")
        self.assertEqual(result["signals"]["technologies"], [])
        self.assertEqual(result["signals"]["metrics"], [])
        self.assertEqual(len(result["suggestions"]), 3)

    def test_tech_matching_avoids_substring_false_positives(self):
        entry = "Good App\n- Designed to organize notes cleanly without any external tools."
        result = score_project_entry(entry)
        self.assertNotIn("go", result["signals"]["technologies"])

    def test_parse_project_entries_scopes_to_projects_section(self):
        resume = """
        Experience
        Software Engineer | Acme | Jan 2022 - Present
        - Built internal REST API with Python and PostgreSQL.

        Projects
        Resume Analyzer | https://github.com/user/resume-analyzer
        - Automated resume scoring with Python, Flask, and Docker, cutting review time by 60%.

        Task Tracker
        - Built to manage team sprints using React and TypeScript for 200+ users.

        Education
        B.S. Computer Science | 2018 - 2022
        """
        parsed = parse_project_entries(resume)
        self.assertEqual(len(parsed), 2)
        self.assertTrue(parsed[0]["title"].startswith("Resume Analyzer"))
        self.assertEqual(parsed[0]["github_url"], "https://github.com/user/resume-analyzer")
        self.assertEqual(parsed[1]["title"], "Task Tracker")

        summary_result = score_projects(resume)
        self.assertEqual(summary_result["project_count"], 2)
        self.assertGreaterEqual(summary_result["overall_score"], 55)


if __name__ == "__main__":
    unittest.main()
