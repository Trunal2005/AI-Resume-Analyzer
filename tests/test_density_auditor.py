import io
import unittest

from docx import Document

from app import app
from analyzer.density_auditor import audit_resume_density


class DensityAuditorTests(unittest.TestCase):
    """Unit and route tests for Section Density, Variety & Jargon Balance Scorer (Issue #203)."""

    def test_empty_resume_returns_safe_defaults(self):
        result = audit_resume_density("")
        self.assertEqual(result["density_score"], 0)
        self.assertEqual(result["rating"], "No Content")
        self.assertEqual(result["total_words"], 0)
        self.assertEqual(result["section_metrics"], [])
        self.assertEqual(result["bullet_variety"]["bullet_count"], 0)
        self.assertEqual(result["jargon_balance"]["balance_status"], "No Content")

    def test_well_balanced_resume_scores_high(self):
        resume_text = """Skills
Python, Flask, PostgreSQL, Docker, Git

Experience
Software Engineer | Acme Corp
- Built REST APIs in Python and Flask cutting response latency by 30%.
- Automated Docker builds across staging.
- Designed indexed PostgreSQL schemas for analytics queries serving 50k rows daily across internal teams.

Projects
Log Analyzer
- Created a CLI error parser in Python.

Education
B.Tech Computer Science, Example University, 2020 - 2024
"""
        result = audit_resume_density(resume_text)
        self.assertGreaterEqual(result["density_score"], 85)
        self.assertEqual(result["rating"], "Well-Balanced & Scannable")
        self.assertEqual(result["jargon_balance"]["balance_status"], "Balanced")
        self.assertEqual(result["bullet_variety"]["variety_rating"], "Balanced Variety")
        self.assertEqual(result["bullet_variety"]["bullet_count"], 4)
        self.assertGreater(result["jargon_balance"]["technical_hits"], 0)

    def test_detects_dense_section_and_erratic_bullets(self):
        dense_text = """Experience
- Architected and deployed a comprehensive multi-region distributed event processing platform across multiple cloud environments while coordinating weekly reviews, tuning database queries, updating alerting dashboards, writing runbooks, and supporting production release verification workflows for global enterprise customers.
- Fixed bug.
"""
        result = audit_resume_density(dense_text)
        self.assertEqual(result["bullet_variety"]["variety_rating"], "Too Erratic")
        self.assertGreater(result["bullet_variety"]["std_dev"], 14.0)
        exp_metrics = next(m for m in result["section_metrics"] if m["section"] == "experience")
        self.assertEqual(exp_metrics["density_status"], "Dense")
        self.assertLess(result["density_score"], 85)

    def test_detects_uniform_bullets_and_repeated_starters(self):
        repetitive_text = """Experience
- Built one service using Python.
- Built two services using Flask.
- Built three services using Docker.
- Built four services using Redis.
"""
        result = audit_resume_density(repetitive_text)
        self.assertEqual(result["bullet_variety"]["variety_rating"], "Too Uniform")
        self.assertLess(result["bullet_variety"]["std_dev"], 2.0)
        starters = {item["word"]: item["count"] for item in result["bullet_variety"]["repeated_starters"]}
        self.assertEqual(starters.get("built"), 4)
        self.assertTrue(any("built" in rec.lower() for rec in result["recommendations"]))

    def test_detects_filler_heavy_ratio(self):
        filler_text = """Summary
Very motivated and passionate candidate who is really hardworking and basically helps with various great things and multiple stuff effectively and successfully.
"""
        result = audit_resume_density(filler_text)
        self.assertEqual(result["jargon_balance"]["balance_status"], "Filler Heavy")
        self.assertGreater(result["jargon_balance"]["filler_hits"], result["jargon_balance"]["technical_hits"])
        self.assertLess(result["density_score"], 85)

    def test_analyze_route_renders_density_audit_card(self):
        client = app.test_client()
        doc = Document()
        for line in [
            "Jane Doe",
            "Skills",
            "Python, Flask, Docker",
            "Experience",
            "- Built Flask APIs in Python reducing latency by 25%.",
        ]:
            doc.add_paragraph(line)
        buf = io.BytesIO()
        doc.save(buf)
        buf.seek(0)

        resp = client.post(
            "/analyze",
            data={"resume": (buf, "resume.docx")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("densityAuditCard", html)
        self.assertIn("Density, Variety &amp; Jargon Balance", html)
        self.assertIn("Tech/Filler Ratio", html)


if __name__ == "__main__":
    unittest.main()
