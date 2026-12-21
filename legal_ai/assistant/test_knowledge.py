"""Offline tests for the approval workflow, official store and research API."""

import hashlib
import io
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings, Client
from . import knowledge as kb
from .research import search
from .generation import explain_public_passage, SummaryUnavailable

META = dict(
    title="Example manual",
    issuer="Test author",
    kind="Book",
    edition="1",
    topic="Practice",
    jurisdiction="India",
)
PAGES = [
    ("An authorised local source. Sunflower contracts require independent verification.", "text")
]
TESTPDF = b"%PDF-mocked\n%%EOF"


class Documents(SimpleTestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        patcher = override_settings(KNOWLEDGE_DB=Path(t.name) / "isolated.sqlite3")
        patcher.enable()
        self.addCleanup(patcher.disable)

    def draft(self, data=TESTPDF, pages=PAGES, **kw):
        with patch.object(kb, "reader", return_value=pages):
            return kb.ingest(data, META, **kw)[0]

    def post(self, q, **fields):
        return self.client.post(
            "/library/search/", {"query": q, **fields}, content_type="application/json"
        )

    def test_tabs(self):
        for url in ("/", "/library/", "/notes/"):
            self.assertContains(self.client.get(url), "Legal RAG Assistant")

    def test_review_required(self):
        d = self.draft()
        self.assertEqual(self.post("sunflower").json()["sources"], [])
        with self.assertRaises(kb.Problem):
            kb.action(d, "publish", False)
        self.assertEqual(kb.catalogue()[0]["status"], "draft")

    def test_search_and_archive(self):
        d = self.draft()
        kb.action(d, "publish", True)
        src = self.post("sunflower").json()["sources"][0]
        self.assertEqual(src["page"], 1)
        self.assertFalse(src["url"])
        kb.action(d, "reindex", True)
        self.assertEqual(len(search("sunflower")["sources"]), 1)
        kb.action(d, "archive", True)
        self.assertFalse(self.post("sunflower").json()["sources"])
        kb.action(d, "publish", True)
        self.assertEqual(search("sunflower")["sources"][0]["doc"], d)

    def test_replacement_and_rollback(self):
        d = self.draft()
        kb.action(d, "publish", True)
        n = self.draft(b"%PDF-next\n%%EOF", [("Bluebell contract edition two", "text")], replaces=d)
        self.assertTrue(self.post("sunflower").json()["sources"])
        kb.action(n, "publish", True)
        self.assertFalse(self.post("sunflower").json()["sources"])
        self.assertTrue(self.post("bluebell").json()["sources"])
        with self.assertRaises(kb.Problem):
            kb.action(d, "publish", True)
        kb.action(n, "archive", True)
        kb.action(d, "publish", True)
        self.assertTrue(self.post("sunflower").json()["sources"])

    def test_failed_update_leaves_active_index(self):
        d = self.draft()
        kb.action(d, "publish", True)
        with patch.object(kb, "split_page", side_effect=RuntimeError()):
            with self.assertRaises(RuntimeError):
                kb.action(d, "reindex", True)
        self.assertTrue(self.post("sunflower").json()["sources"])

    def test_selected_upload_is_searchable_even_when_it_mentions_an_act(self):
        d = self.draft(pages=[("Hindu Marriage Act section 13B authorised notes", "text")])
        kb.action(d, "publish", True)
        result = search("Hindu Marriage Act section 13B", document=d)
        self.assertEqual(result["sources"][0]["doc"], d)
        self.assertFalse(result["sources"][0]["code"])

    def test_duplicate(self):
        d = self.draft()
        self.assertEqual(kb.ingest(TESTPDF, META), (d, False))
        self.assertEqual(len(kb.catalogue()), 1)

    def test_malformed(self):
        for raw in (b"not a PDF", b"%PDF-no-EOF", TESTPDF):
            with self.assertRaises(kb.Problem):
                kb.ingest(raw, META)
        self.assertFalse(kb.catalogue())

    def test_incomplete_text_never_published(self):
        d = self.draft(pages=PAGES + [("", "unreadable")])
        with self.assertRaises(kb.Problem):
            kb.action(d, "publish", True)
        self.assertFalse(kb.catalogue(True))

    def test_private_upload_never_sent_to_groq(self):
        doc = self.draft()
        kb.action(doc, "publish", True)
        with patch("assistant.generation.request_summary") as cloud:
            resp = self.post("sunflower", document=doc, use_ai=True).json()
            self.assertEqual(resp["status"], "partial")
            self.assertIn("local", resp["warning"])
            cloud.assert_not_called()

    def test_public_code_cannot_be_forged(self):
        fake = dict(META, code="HMA", url="https://indiacode.gov.in", status="active")
        with patch.object(kb, "reader", return_value=PAGES):
            kb.ingest(TESTPDF, fake)
        self.assertFalse(kb.catalogue()[0]["code"])
        self.assertFalse(kb.catalogue()[0]["url"])
        with self.assertRaises(kb.Problem):
            kb.ingest(TESTPDF, code="HMA")

    def test_decision_not_sent(self):
        with self.assertRaises(SummaryUnavailable):
            explain_public_passage({"code": "RN"})

    def test_tamper(self):
        doc = self.draft()
        with kb.connect(True) as db:
            db.execute("UPDATE documents SET original=? WHERE id=?", (b"damaged", doc))
        with self.assertRaises(kb.Problem):
            kb.action(doc, "publish", True)

    def test_literal_search_and_private_filter(self):
        doc = self.draft()
        kb.action(doc, "publish", True)
        hidden = self.draft(b"%PDF-secret\n%%EOF")
        for q in (
            '"OR *() NEAR***',
            'x" &&***',
            "%5$; %%",
            "SELECT DROP TABLE;",
            "criminal record sunflower",
        ):
            self.assertFalse(self.post(q).json()["sources"])
        self.assertFalse(self.post("sunflower", document=hidden).json()["sources"])
        self.assertTrue(search("sunflower")["sources"])

    def test_first_party_statute(self):
        fixture = kb.OFFICIAL["HMA"].copy()
        fixture.update(pages=1, first=1, last=1, digest=hashlib.sha256(TESTPDF).hexdigest())
        text = "The Hindu Marriage Act, 1955 [As on the 15th April, 2026]\n13B. Divorce by mutual consent.—A synthetic test sentence."
        with (
            patch.dict(kb.OFFICIAL, {"HMA": fixture}),
            patch.object(kb, "reader", return_value=[(text, "text")]),
        ):
            d, _ = kb.ingest(TESTPDF, code="HMA")
            found = search("Section 13B HMA")["sources"][0]
            self.assertEqual(found["label"], "Section 13B")
            self.assertTrue(found["url"].endswith("#page=1"))
            with patch("assistant.generation.request_summary", return_value="summary") as cloud:
                self.assertEqual(explain_public_passage(found), "summary")
                self.assertNotIn("Section 13B HMA", str(cloud.call_args))
                with self.assertRaises(SummaryUnavailable):
                    explain_public_passage(dict(found, body="other text"))
            with self.assertRaises(kb.Problem):
                self.draft(b"%PDF-new\n%%EOF", replaces=d)

    def test_mismatched_title(self):
        fixture = dict(kb.OFFICIAL["HMA"], pages=1, digest=hashlib.sha256(TESTPDF).hexdigest())
        with (
            patch.dict(kb.OFFICIAL, {"HMA": fixture}),
            patch.object(kb, "reader", return_value=PAGES),
        ):
            with self.assertRaises(kb.Problem):
                kb.ingest(TESTPDF, code="HMA")

    def test_no_ambiguous_references(self):
        for q in ("section 12", "Article 21 BNSS", "Section 13B and 24 HMA", "SMA or HMA"):
            self.assertFalse(self.post(q).json()["sources"])

    def test_upload_endpoint(self):
        def form():
            return dict(META, pdf=SimpleUploadedFile("file.pdf", TESTPDF))

        self.assertEqual(self.client.post("/library/upload/", form()).status_code, 400)
        with patch.object(kb, "reader", return_value=PAGES):
            response = self.client.post("/library/upload/", dict(form(), rights="yes"), follow=True)
            self.assertContains(response, "Approve and index")
            d = kb.catalogue()[0]["id"]
            self.assertContains(
                self.client.post("/library/upload/", dict(form(), rights="yes"), follow=True),
                "No duplicate",
            )
        self.assertEqual(
            self.client.post(f"/library/{d}/action/", {"action": "publish"}).status_code, 400
        )
        self.assertEqual(
            self.client.post(
                f"/library/{d}/action/", {"action": "publish", "confirm": "yes"}
            ).status_code,
            302,
        )
        self.assertContains(self.client.get(f"/library/{d}/"), "Upload a replacement")
        self.assertEqual(self.client.get(f"/library/{d}/?page=2").status_code, 404)
        self.assertEqual(self.client.get(f"/library/{d}/page/2/").status_code, 404)

    def test_semantic_local(self):
        d = self.draft()
        kb.action(d, "publish", True)
        with patch("assistant.research.semantic.rank_passages", return_value=[0.9]):
            self.assertIn("MiniLM", search("sunflower", by_meaning=True)["search"])
        with patch("assistant.research.semantic.rank_passages", return_value=[]):
            self.assertIn("unavailable", search("sunflower", by_meaning=True)["search"])

    def test_escaped(self):
        d = self.draft(pages=[("<script>never_execute()</script>", "text")])
        response = self.client.get(f"/library/{d}/")
        self.assertContains(response, "&lt;script&gt;")
        self.assertNotContains(response, "<script>never_execute()")

    def test_access_controls(self):
        c = Client(enforce_csrf_checks=True)
        for url in ["/library/search/", "/library/upload/", "/library/1/action/"]:
            self.assertEqual(c.post(url).status_code, 403)
            self.assertEqual(c.get(url).status_code, 405)
        self.assertEqual(c.get("/library/", REMOTE_ADDR="192.0.2.1").status_code, 403)

    def test_validation(self):
        for raw in [
            "[]",
            "null",
            "{",
            json.dumps({"query": "text", "use_ai": "yes"}),
            json.dumps({"query": "hey", "url": "https://example.org"}),
        ]:
            self.assertEqual(
                self.client.post(
                    "/library/search/", raw, content_type="application/json"
                ).status_code,
                400,
            )

    def test_multiline_headings(self):
        view = list(
            kb.split_page("4. First part\nanother line\nand a third line.—Text.", "COI", 34)
        )
        self.assertEqual(view[0][0], "Article 4")

    def test_directory_not_a_heading(self):
        view = list(kb.split_page("21. Test.—Only a contents entry.", "COI", 5))
        self.assertFalse(view[0][1])

    def test_ocr_scan(self):
        from PIL import Image, ImageDraw, ImageFont
        import os

        font = Path(os.environ.get("WINDIR", ".")) / "Fonts" / "arial.ttf"
        if not font.exists():
            self.skipTest("English Windows OCR fixture requires Windows")
        page = Image.new("RGB", (1180, 350), "white")
        ImageDraw.Draw(page).text(
            (45, 110),
            "Legal document verification sample",
            font=ImageFont.truetype(str(font), 50),
            fill="black",
        )
        buf = io.BytesIO()
        page.save(buf, format="PDF")
        raw = buf.getvalue()
        output = kb.reader(raw)
        self.assertEqual(output[0][1], "ocr")
        self.assertIn("verification", output[0][0].lower())
        self.assertTrue(kb.reader(raw, 1).startswith(b"\x89PNG"))
