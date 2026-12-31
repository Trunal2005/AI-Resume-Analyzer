"""Each comparison tool has its own page, and long resumes fit the session (#201)."""

import io
import secrets
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from docx import Document

from analyzer.roadmap_store import ANALYSIS_LIFETIME_SECONDS, RoadmapStore
from app import app

ORIGINAL = """Jane Doe
jane@example.com
+1 555 010 0199
Skills
Python, Flask
Projects
Built a Flask app for booking rooms."""
REVISED = ORIGINAL.replace("Python, Flask", "Python, Flask, Docker")


class Forms(HTMLParser):
    """Collect the action and the named fields of every form on a page."""

    def __init__(self, html):
        super().__init__()
        self.forms = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.forms.append({"action": attrs["action"], "fields": {}})
        elif self.forms and attrs.get("name"):
            self.forms[-1]["fields"][attrs["name"]] = attrs.get("value") or ""

    def with_field(self, name):
        return next(form for form in self.forms if name in form["fields"])


def docx(text):
    document = Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    stream = io.BytesIO()
    document.save(stream)
    stream.seek(0)
    return stream, "resume.docx"


class CompareToolTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "roadmaps.sqlite3"
        for patcher in (
            patch.dict(app.config, {"ROADMAP_DATABASE": self.database}),
            patch("analyzer.duplicate_detector.get_embedding_model", return_value=None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = app.test_client()

    def analyze(self, text=ORIGINAL, **fields):
        response = self.client.post("/analyze", data={"resume": docx(text), **fields})
        self.assertEqual(response.status_code, 200)
        return response

    def submit(self, page, field, **data):
        """Open a page and submit the form that has this field, like a browser."""
        form = Forms(self.client.get(page).get_data(as_text=True)).with_field(field)
        self.assertLessEqual(set(data), set(form["fields"]))
        return self.client.post(
            form["action"], data=data, content_type="multipart/form-data"
        )

    def benchmark(self, text):
        response = self.client.post(
            "/compare-benchmark", data={"resume_b": docx(text)},
            headers={"Accept": "application/json"},
        )
        self.assertEqual(response.status_code, 200)
        return response.get_json()["comparison"]

    def test_no_two_pages_share_a_url(self):
        owners = {}
        for rule in app.url_map.iter_rules():
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                self.assertNotIn((rule.rule, method), owners)
                owners[rule.rule, method] = rule.endpoint

    def test_each_tool_works_through_its_own_form(self):
        before_after = self.submit(
            "/compare", "before_resume", before_resume=docx(ORIGINAL),
            after_resume=docx(REVISED), job_description="Required: Docker",
        )
        self.assertEqual(before_after.status_code, 200)
        self.assertIn(b"Score changes", before_after.data)

        revisions = self.submit(
            "/compare-revisions", "resume_v1", resume_v1=ORIGINAL, resume_v2=REVISED,
        )
        self.assertEqual(revisions.status_code, 200)
        self.assertIn(b"+ Docker", revisions.data)

        benchmark = self.submit(
            "/compare-benchmark", "resume_a",
            resume_a=docx(ORIGINAL), resume_b=docx(REVISED),
        )
        self.assertEqual(benchmark.status_code, 200)
        self.assertIn(b"+ Docker", benchmark.data)

    def test_menu_links_to_every_tool(self):
        home = self.client.get("/").get_data(as_text=True)
        for url in ("/compare", "/compare-revisions", "/compare-benchmark"):
            self.assertIn(f'href="{url}"', home)

    def test_simulate_text_revision_opens_with_the_resume_filled_in(self):
        results = Forms(self.analyze().get_data(as_text=True))
        form = results.with_field("prefill_only")
        page = self.client.post(form["action"], data=form["fields"])
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.get_data(as_text=True).count("jane@example.com"), 2)

    def test_long_resume_keeps_the_cookie_small_and_the_roadmap_open(self):
        # Random words keep cookie compression from hiding a regression.
        words = " ".join(secrets.token_hex(4) for _ in range(1500))
        response = self.analyze(f"{ORIGINAL}\n{words}")
        self.assertLess(len(response.headers["Set-Cookie"]), 1024)
        self.assertEqual(
            self.client.get("/roadmap", follow_redirects=True).status_code, 200
        )
        with self.client.session_transaction() as session:
            self.assertEqual(set(session), {"roadmap_id", "roadmap_owner"})

    def test_unchanged_resume_benchmarks_as_unchanged(self):
        # Longer than the 12,000 characters the cookie used to keep.
        lines = "\n".join(f"Finished task {n} for the team." for n in range(600))
        resume = f"{ORIGINAL}\n{lines}"
        for profile in ("default", "senior_lead"):
            with self.subTest(profile=profile):
                self.analyze(resume, scoring_profile=profile)
                comparison = self.benchmark(resume)
                self.assertEqual(comparison["overall_delta"], 0)
                self.assertEqual(comparison["added_skills"], [])
                self.assertEqual(comparison["bullet_diff"]["added_lines"], [])

    def test_benchmark_uses_the_latest_analysis_of_this_session_only(self):
        self.analyze(ORIGINAL)
        self.analyze(REVISED)
        self.assertEqual(self.benchmark(ORIGINAL)["dropped_skills"], ["Docker"])

        stranger = app.test_client().post(
            "/compare-benchmark", data={"resume_b": docx(REVISED)}
        )
        self.assertEqual(stranger.status_code, 400)
        self.assertIn(b"analyze a resume first", stranger.data)

    def test_benchmark_reports_unreadable_files_without_internal_details(self):
        for name, content in (("a.pdf", b"%PDF-1.4 broken"), ("a.txt", b"text")):
            with self.subTest(name=name):
                response = self.client.post("/compare-benchmark", data={
                    "resume_a": docx(ORIGINAL),
                    "resume_b": (io.BytesIO(content), name),
                })
                self.assertEqual(response.status_code, 400)
                self.assertNotIn(str(app.config["UPLOAD_FOLDER"]).encode(), response.data)

    def test_expired_analysis_is_deleted(self):
        store = RoadmapStore(self.database)
        with patch("analyzer.roadmap_store.time.time", return_value=1000):
            store.save_analysis("owner", {"text": ORIGINAL})
            self.assertEqual(store.get_analysis("owner"), {"text": ORIGINAL})
        later = 1000 + ANALYSIS_LIFETIME_SECONDS
        with patch("analyzer.roadmap_store.time.time", return_value=later):
            self.assertIsNone(store.get_analysis("owner"))
        with patch("analyzer.roadmap_store.time.time", return_value=1000):
            self.assertIsNone(store.get_analysis("owner"))

    def test_oversized_before_after_upload_returns_to_the_same_form(self):
        with patch("app.MAX_RESUME_BYTES", -512 * 1024):  # leaves a limit of 0
            response = self.client.post("/compare", data={"before_resume": docx("x")})
        self.assertEqual(response.status_code, 413)
        page = Forms(response.get_data(as_text=True))
        self.assertEqual(page.with_field("before_resume")["action"], "/compare")


if __name__ == "__main__":
    unittest.main()
