"""Fictional questions only. Use isolated databases and never send anything to Groq."""

from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import mock, SkipTest
from urllib.parse import urlencode

from django.conf import settings
from django.test import Client, SimpleTestCase, override_settings

from . import knowledge as kb
from .case_analysis import analyse
from .case_semantics import Evidence
from .incident_help import incident, simple_report
from .short_answers import ANSWERS, PAGES, reference, resolve

PROMPT = "i got assulted by a female frnd what to do"
ORIGIN = "http://127.0.0.1:8000"


class IncidentHelp(SimpleTestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        change = override_settings(KNOWLEDGE_DB=Path(tmp.name) / "test.sqlite3")
        change.enable()
        self.addCleanup(change.disable)

    def test_research_to_clarification(self):
        c = Client(enforce_csrf_checks=True, HTTP_HOST="127.0.0.1:8000")
        page = c.get("/")
        self.assertContains(page, "Continue in Case Analysis")
        self.assertEqual(page["Referrer-Policy"], "same-origin")
        token = c.cookies["csrftoken"].value
        with (
            mock.patch("assistant.short_answers.search") as search,
            mock.patch("assistant.knowledge_views.explain_public_passage") as api,
            mock.patch("assistant.case_semantics.semantic.embed") as model,
        ):
            response = c.post(
                "/library/search/",
                {"query": PROMPT, "use_semantic": True, "use_ai": True},
                content_type="application/json",
                HTTP_X_CSRFTOKEN=token,
                HTTP_ORIGIN=ORIGIN,
            )
            self.assertEqual(response.json()["status"], "incident")
            self.assertTrue(response.json()["case"]["safety"])
            self.assertFalse(response.json()["sources"])
            self.assertNotContains(response, PROMPT)
            self.assertIn("no-store", response["Cache-Control"])
            payload = urlencode(dict(summary=PROMPT, csrfmiddlewaretoken=token))
            page = c.post(
                "/cases/",
                payload,
                content_type="application/x-www-form-urlencoded",
                HTTP_ORIGIN=ORIGIN,
            )
            self.assertContains(page, PROMPT)
            self.assertContains(page, "15100")
            self.assertContains(page, "More information needed")
            report = page.context["report"]
            self.assertTrue(report["date_issue"])
            self.assertEqual({q["key"] for q in report["questions"]}, {"injury", "exception"})
            self.assertFalse(report["items"])
            self.assertNotIn("Domestic violence remedies", report["categories"])
            self.assertNotContains(page, "Possible statutory punishment")
            self.assertEqual(
                c.post(
                    "/cases/",
                    payload,
                    content_type="application/x-www-form-urlencoded",
                    HTTP_ORIGIN="https://example.org",
                ).status_code,
                403,
            )
            search.assert_not_called()
            api.assert_not_called()
            model.assert_not_called()

    def test_wording_variations(self):
        for q, expected in [
            ("A female frnd assualted me", "harm"),
            ("I was ASSAUTED by a stranger!", "harm"),
            ("my husband beats me every day", "harm"),
            ("he slaped me yesterday", "harm"),
            ("Someone is threatning me", "threat"),
            ("I was threatened by a friend", "threat"),
            ("he said he will kill me", "threat"),
            ("someone stole my fone", "property"),
            ("a stranger snached my purse", "property"),
            ("He blocked my path", "movement"),
            ("They locked me in a room", "movement"),
            ("I have a land dispute", "civil"),
            ("I want a divorse", "family"),
            ("He punched me and stole my wallet", "mixed"),
        ]:
            with self.subTest(q=q):
                result = incident(q)
                self.assertEqual(result["topic"], expected)
                self.assertEqual(result["safety"], expected not in {"property", "civil", "family"})

    def test_no_assumptions(self):
        for q in (
            "She insulted me",
            "my friend did not hit me",
            "My phone is missing",
            "He took my phone with my permission",
            "How is assault defined?",
            "What is theft?",
            "I need car maintenance",
            "I was hit, explain BNS Section 131",
            "I got assaulted, Article 21",
            "I got hit BNS 131",
            "I got hit §131",
            "I got assaulted, check criminal records",
        ):
            with self.subTest(q=q):
                self.assertIsNone(incident(q))
        self.assertFalse(simple_report(PROMPT + " with a blade"))
        self.assertFalse(simple_report(PROMPT + " and broke my arm"))

    def test_optional_semantics_for_indirect_reports(self):
        with mock.patch(
            "assistant.incident_help.interpret", return_value=Evidence(("confine",), "model")
        ) as model:
            q = "I was prevented from getting out of the room by someone securing all exits around me"
            self.assertEqual(incident(q, True)["topic"], "movement")
            self.assertIsNone(incident(q))
            self.assertIsNone(incident("Explain Article 21 to me", True))
            model.assert_called_once()

    def test_ambiguous_questions_and_missing_sources(self):
        for q in (
            "I lost my phone",
            "she did not hit me",
            "I need bail",
            "can I get maintenance from my husband",
            "I want a divorce",
            "theft and snatching",
            "how does theft work in Canada",
            "xylophone pongpong",
        ):
            with self.subTest(q=q):
                r = resolve(q)
                self.assertEqual(r["status"], "clarify")
                self.assertFalse(r["sources"])
        for q in (
            "Article 21",
            "what is my right to life",
            "what is theft",
            "Check criminal records, someone hit me",
        ):
            with self.assertRaises(kb.Problem):
                resolve(q)

    def test_no_private_provider_on_incidents(self):
        with mock.patch("assistant.knowledge_views.explain_public_passage") as api:
            for q in (
                "A stranger stole my phone",
                "my neighbour threatened me",
                "he locked me inside a room",
                "I lost my mobile",
                "I have a property dispute",
            ):
                r = self.client.post(
                    "/library/search/",
                    {"query": q, "use_ai": True},
                    content_type="application/json",
                )
                self.assertIn(r.json()["status"], ("incident", "clarify"))
                self.assertNotContains(r, q)
            api.assert_not_called()


class PublicQuestions(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        source = Path(settings.KNOWLEDGE_DB)
        if not source.is_file():
            raise SkipTest("Install the official library for public question tests.")
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        change = override_settings(KNOWLEDGE_DB=Path(tmp.name) / "public.sqlite3")
        change.enable()
        cls.addClassCleanup(change.disable)
        # Copy only official, active documents. Never copy private uploads or logs.
        with (
            kb.connect(write=True) as db,
            closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
        ):
            for code in sorted({key.split()[0] for key in PAGES} | {"SMA"}):
                doc = src.execute(
                    "SELECT * FROM documents WHERE code=? AND digest=? AND status='active'",
                    (code, kb.OFFICIAL[code]["digest"]),
                ).fetchone()
                if not doc:
                    raise AssertionError(f"Official edition missing: {code}")
                db.execute("INSERT INTO documents VALUES (" + ",".join("?" for _ in doc) + ")", doc)
                for table, count in (("pages", 4), ("parts", 6)):
                    db.executemany(
                        f"INSERT INTO {table} VALUES (" + ",".join("?" for _ in range(count)) + ")",
                        src.execute(f"SELECT * FROM {table} WHERE doc=?", (doc[0],)),
                    )

    def test_every_note_has_verified_support(self):
        self.assertEqual(set(PAGES), set(ANSWERS))
        for key in ANSWERS:
            with self.subTest(key=key):
                r = resolve(reference(key))
                self.assertIn(ANSWERS[key], r["answer"])
                self.assertEqual(r["last_page"], PAGES[key]["last"])

    def test_common_questions(self):
        for q, key in [
            ("how to file fir if police refuses", "BNSS 173"),
            ("police is not taking my complaint", "BNSS 173"),
            ("What is zero FIR?", "BNSS 173"),
            ("Can I get bail before arrest?", "BNSS 482"),
            ("what is my right to life?", "COI 21"),
            ("Is there equality before law?", "COI 14"),
            ("can WhatsApp chats be used as proof in court?", "BSA 63"),
            ("What is the punishment for theft?", "BNS 303"),
            ("what is snatching?", "BNS 304"),
            ("what is criminal intimidation", "BNS 351"),
            ("we both want a divorse", "HMA 13B"),
            ("Can my husband throw me out of our home?", "DV 17"),
            ("What is the legal age to marry under HMA?", "HMA 5"),
            ("Explain right to education", "COI 21A"),
            ("I got scammed through UPI", "BNS 318"),
        ]:
            with self.subTest(q=q):
                r = resolve(q)
                self.assertIn(ANSWERS[key], r["answer"])
                self.assertIn("PDF page", r["citation"])
                self.assertEqual(r["sources"][0]["code"], key.split()[0])

    def test_routing_with_a_named_law_or_service(self):
        for q, key in [
            ("How does BNS define theft?", "BNS 303"),
            ("Can the police arrest me without a warrant?", "BNSS 35"),
            ("My colleague cheated me and took my money through UPI", "BNS 318"),
            ("What is a breach of a protection order?", "DV 31"),
            ("Does the Constitution protect free speech?", "COI 19"),
            ("What is the punishment for assault?", "BNS 131"),
            ("What is defamation?", "BNS 356"),
            ("What is the punishment for murder?", "BNS 103"),
            ("I want to file an FIR for my stolen phone", "BNSS 173"),
        ]:
            with self.subTest(q=q):
                self.assertIn(ANSWERS[key], resolve(q)["answer"])
        self.assertEqual(resolve("I lost my mobile")["resource"], "phone")
        self.assertEqual(resolve("Someone stole my fone")["resource"], "phone")
        self.assertEqual(resolve("I got scammed through UPI")["resource"], "fraud")
        self.assertNotIn("resource", resolve("Someone stole my wallet"))
        self.assertFalse(resolve("My phone was not stolen")["sources"])

    def test_general_questions_outside_the_curated_notes(self):
        r = resolve("Please explain kidnapping in simple words")
        self.assertEqual(r["sources"][0]["label"], "Section 137")
        self.assertEqual(r["search"], "Matching statutory heading")
        self.assertNotIn("answer", r)
        r = resolve("What is the punishment for domestic violence?")
        self.assertEqual(r["status"], "clarify")
        self.assertIn("DV Section 31", r["choices"])

    def test_scope_and_explicit_requests(self):
        coi = resolve("Article 21")["sources"][0]["doc"]
        r = resolve("BNS Section 131")
        self.assertEqual(r["sources"][0]["label"], "Section 131")
        self.assertEqual(r["search"], "Exact heading")
        with self.assertRaises(kb.Problem):
            resolve("BNS Section 131", coi)
        with self.assertRaises(kb.Problem):
            resolve("Article 21 and Article 22")
        for r in (
            resolve("I need bail"),
            resolve("I need maintenance"),
            resolve("I want to divorce"),
        ):
            for choice in r["choices"]:
                self.assertTrue(resolve(choice)["sources"])

    def test_facts_needed_before_suggesting_a_provision(self):
        answers = dict(injury="ordinary", means="ordinary", intent="yes", exception="no")
        self.assertFalse(analyse(PROMPT, "", answers)["items"])
        complete = analyse(PROMPT, "2025-08-10", answers)
        self.assertEqual([i["section"] for i in complete["items"]], ["115(2)"])

    def test_withhold_on_changed_continuation_page(self):
        target = resolve("What is theft?")["sources"][0]["doc"]
        with kb.connect(write=True) as db:
            old = db.execute(
                "SELECT content FROM pages WHERE doc=? AND page=89", (target,)
            ).fetchone()[0]
            db.execute("UPDATE pages SET content='changed' WHERE doc=? AND page=89", (target,))
        try:
            with self.assertRaises(kb.Problem):
                resolve("What is theft?")
        finally:
            with kb.connect(write=True) as db:
                db.execute("UPDATE pages SET content=? WHERE doc=? AND page=89", (old, target))
