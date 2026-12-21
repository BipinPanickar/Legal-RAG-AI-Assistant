"""Fictional regression cases. All integration checks use a temporary, isolated library."""

import re
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock, SkipTest
from urllib.parse import urlencode

from django.conf import settings
from django.test import Client, SimpleTestCase, override_settings

from . import knowledge as kb
from .case_analysis import analyse
from .case_law import RULES, Sources, SourceError, PINS
from .case_views import EXAMPLES

DAY = "2025-08-10"
NO_DEF = {"exception": "no"}
HIT = EXAMPLES[0][1]
MISSING = EXAMPLES[1][1]
THREAT = EXAMPLES[2][1]


def refs(report):
    return [i["section"] for i in report["items"]]


class Limits(SimpleTestCase):
    def test_vague_assault(self):
        r = analyse("A person got assulted by another person.")
        self.assertIn("date", r["date_issue"])
        self.assertEqual({q["key"] for q in r["questions"]}, {"injury", "exception"})
        self.assertFalse(r["items"])

    def test_date_boundaries(self):
        for s, d in [
            ("On 30 June 2024 ", ""),
            ("30/06/2024 ", ""),
            ("", "2024-06-30"),
            ("", "2100-01-02"),
            ("31/02/2025 ", ""),
            ("in 2021 ", DAY),
            ("2025-01-01 ", DAY),
            ("", "2025-02-29"),
        ]:
            with self.subTest(date=d, text=s):
                r = analyse(s + HIT, d)
                self.assertTrue(r["date_issue"])
                self.assertEqual(refs(r), [])

    def test_do_not_infer_from_ambiguous_or_out_of_scope_summaries(self):
        for s in [
            "My neighbour was rude to me.",
            "A broken laptop was taken to a shop.",
            "Can I check someone's criminal record?",
            "He accidentally punched her, causing a bruise. No weapon used.",
            "A person didn't punch him. No injuries.",
            "Someone punched me in private defence, causing a bruise. No weapon.",
            "An unarmed person deliberately punched a child, causing minor injuries.",
            "An unarmed person deliberately punched a 16-year-old, causing pain.",
            "An adult threatened to kill me to scare me in London.",
            "He never threatened to kill me to force a withdrawal.",
            "They threatened to hit me.",
            "He intentionally injured me with acid, causing serious harm.",
            "A fight ended with one adult unarmed, punched and in pain.",
            "The suspect is accused of theft from a dwelling.",
            "I deny that I threatened to kill her to force a payment.",
            "He intentionally punched a person in a caste attack, causing pain. No weapon.",
            "An unarmed person was punched to death and died.",
            "A person punched me and stole a wallet.",
            "A man took my purse from a train without consent.",
            "An unarmed man deliberately punched me causing pain with an iron rod.",
            "A man deliberately punched me, causing a suspected fracture. No weapon.",
            "A man punched me causing an injury.",
            "Someone intentionally assaulted me and fractured my arm. No weapon.",
            "An adult was kicked and was hospitalised. No weapon.",
            "An adult threatened to kill me to scare me using an unknown number.",
        ]:
            with self.subTest(s=s):
                r = analyse(s, DAY, NO_DEF)
                self.assertFalse(r["items"])
                self.assertFalse(r["criminal"])

    def test_contradictions_do_not_select_law(self):
        for s in [
            "A person threatened to kill me. He had no intent to scare me.",
            "He deliberately hit me unarmed. I suffered severe injuries and pain.",
            "He deliberately hit me unarmed causing pain but no injuries.",
            "My wife wants divorce by mutual consent under Hindu Marriage Act without my consent.",
            "He deliberately punched me while armed with a knife causing minor injuries.",
            "He deliberately shot me with a gun, causing minor pain.",
            "A person threatened to kill me but did not mean to scare me.",
        ]:
            with self.subTest(s=s):
                self.assertFalse(refs(analyse(s, DAY, NO_DEF)))

    def test_exception_answer(self):
        self.assertEqual(
            refs(
                analyse(
                    "He deliberately punched me, causing pain. No weapons.",
                    DAY,
                    {"exception": "yes"},
                )
            ),
            [],
        )

    def test_missing_intent(self):
        r = analyse("An unarmed person hit me causing a bruise.", DAY, NO_DEF)
        self.assertTrue(any(q["key"] == "intent" for q in r["questions"]))
        self.assertFalse(r["items"])

    def test_negative_force(self):
        self.assertFalse(
            analyse("He pushed me. No injury.", DAY, dict(NO_DEF, force="no"))["items"]
        )

    def test_missing_date(self):
        self.assertFalse(analyse(HIT)["items"])

    def test_conflict(self):
        self.assertFalse(analyse(HIT, DAY, {"injury": "serious"})["items"])

    def test_urgent_notice(self):
        self.assertIn("emergency", analyse("I am in immediate danger")["notice"])

    def test_unavailable_library(self):
        with mock.patch.object(kb, "connect", side_effect=sqlite3.OperationalError("private")):
            r = analyse(HIT, DAY)
            self.assertFalse(r["items"])
            self.assertNotIn("private", str(r["notes"]))


class Web(SimpleTestCase):
    url = "/cases/"

    def post(self, client, **data):
        return client.post(
            self.url, urlencode(data), content_type="application/x-www-form-urlencoded"
        )

    def test_web(self):
        page = self.client.get(self.url)
        self.assertContains(page, "Analyse a case")
        self.assertEqual(page["Referrer-Policy"], "same-origin")
        self.assertIn("no-store", page["Cache-Control"])
        self.assertEqual(self.client.get(self.url, REMOTE_ADDR="10.0.0.1").status_code, 403)
        self.assertEqual(self.client.put(self.url).status_code, 405)
        self.assertContains(self.post(self.client, summary=MISSING), "Clarify the facts")

    def test_csrf(self):
        c = Client(enforce_csrf_checks=True)
        page = c.get(self.url)
        token = re.search(r'name="csrfmiddlewaretoken" value="(.*?)"', page.content.decode())[1]
        self.assertEqual(self.post(c, summary=MISSING).status_code, 403)
        self.assertEqual(self.post(c, summary=MISSING, csrfmiddlewaretoken=token).status_code, 200)

    def test_same_site_form_origin(self):
        c = Client(enforce_csrf_checks=True)
        page = c.get(self.url, HTTP_HOST="127.0.0.1:8000")
        token = re.search(r'name="csrfmiddlewaretoken" value="(.*?)"', page.content.decode())[1]
        for origin, expected in [
            ("null", 403),
            ("http://other.invalid", 403),
            ("http://127.0.0.1:8000", 200),
        ]:
            result = c.post(
                self.url,
                urlencode(dict(summary=MISSING, csrfmiddlewaretoken=token)),
                content_type="application/x-www-form-urlencoded",
                HTTP_ORIGIN=origin,
                HTTP_HOST="127.0.0.1:8000",
            )
            self.assertEqual(result.status_code, expected)

    def test_malformed(self):
        for d in (
            {"summary": "x"},
            {"summary": "x" * 2001},
            {"summary": HIT, "use_ai": "1"},
            {"summary": MISSING, "means": "hammer"},
        ):
            self.assertEqual(self.post(self.client, **d).status_code, 400)
        self.assertEqual(
            self.client.post(
                self.url,
                "summary=assault&summary=two",
                content_type="application/x-www-form-urlencoded",
            ).status_code,
            400,
        )

    def test_summary_escaped(self):
        page = self.post(self.client, summary="<script>alert(1)</script> A person was hit.")
        self.assertContains(page, "&lt;script&gt;")
        self.assertNotContains(page, "<script>alert")


class OfficialLibraryFixture(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        src = Path(settings.KNOWLEDGE_DB)
        if not src.exists():
            raise SkipTest("Install the official library for case integration tests.")
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        test_db = Path(tmp.name) / "test.sqlite3"
        cls.settings_context = override_settings(KNOWLEDGE_DB=test_db)
        cls.settings_context.enable()
        cls.addClassCleanup(cls.settings_context.disable)
        # Only copy required official sheets and original public PDFs, never local uploads.
        with kb.connect(write=True) as db:
            from contextlib import closing

            with closing(sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)) as original:
                for code, pin in PINS.items():
                    row = original.execute(
                        "SELECT * FROM documents WHERE code=? AND digest=? AND status='active'",
                        (code, pin["digest"]),
                    ).fetchone()
                    if not row:
                        raise AssertionError(
                            f"Required official edition missing or inactive: {code}"
                        )
                    db.execute(
                        "INSERT INTO documents VALUES (" + ",".join("?" for _ in row) + ")", row
                    )
                    db.executemany(
                        "INSERT INTO pages VALUES (?,?,?,?)",
                        original.execute("SELECT * FROM pages WHERE doc=?", (row[0],)),
                    )


class LibraryCases(OfficialLibraryFixture):
    def test_all_penalties_and_schedules(self):
        # Independent expected fragments and schedule labels, including minima.
        wanted = {
            "115(2)": ("1 year", "₹10,000", "ten thousand rupees", False, True),
            "117(2)": ("7 years", "fine", "seven years", True, True),
            "118(1)": ("3 years", "₹20,000", "twenty thousand rupees", True, False),
            "118(2)": ("Life", "1 to 10 years", "less than one year", True, False),
            "131": ("3 months", "₹1,000", "three months", False, True),
            "126(2)": ("1 month", "₹5,000", "simple imprisonment", True, True),
            "127(2)": ("1 year", "₹5,000", "one year", True, True),
            "127(3)": ("3 years", "₹10,000", "three years", True, True),
            "127(4)": ("5 years", "at least ₹10,000", "less than ten thousand", True, False),
            "303(2)": ("3 years", "community service", "five thousand rupees", True, False),
            "304(2)": ("3 years", "fine", "three years", True, False),
            "351(2)": ("2 years", "fine", "two years", False, True),
            "351(3)": ("7 years", "fine", "seven years", False, True),
        }
        self.assertEqual(set(wanted), set(RULES))
        with kb.connect() as db:
            reader = Sources(db)
            for key, (term, fine, quote, cog, bail) in wanted.items():
                with self.subTest(section=key):
                    x = reader.criminal(key, value="high")
                    self.assertIn(term, x["penalty"])
                    self.assertIn(fine, x["penalty"])
                    self.assertIn(quote, x["quote"])
                    self.assertEqual(
                        x["classification"],
                        ("Cognizable" if cog else "Non-cognizable")
                        + " · "
                        + ("Bailable" if bail else "Non-bailable"),
                    )
                    self.assertEqual(x["refs"][-1]["code"], "BNSS")
                    for ref in x["refs"]:
                        self.assertTrue(ref["url"].endswith("#page=" + str(ref["page"])))

    def test_positive_summaries(self):
        for s, answers, expected in [
            (HIT, {}, "115(2)"),
            (
                "He deliberately slapped me with bare hands, causing pain. No fracture.",
                NO_DEF,
                "115(2)",
            ),
            ("He hit me while unarmed and deliberately broke my arm.", NO_DEF, "117(2)"),
            (
                "A person deliberately stabbed me with a knife, causing a small cut.",
                NO_DEF,
                "118(1)",
            ),
            (
                "He stabbed me with a knife, causing a confirmed fracture.",
                dict(NO_DEF, grave_intent="yes"),
                "118(2)",
            ),
            ("He pushed me. No pain or injury.", dict(NO_DEF, force="yes"), "131"),
            ("He raised his fist as if about to strike me.", dict(NO_DEF, gesture="yes"), "131"),
            ("He blocked my path on a public road.", {"route": "yes"}, "126(2)"),
            ("He locked me in a room against my will for two hours.", {}, "127(2)"),
            ("He confined me against my will for 3 days.", {}, "127(3)"),
            ("A locked B inside a room for ten days. B could not leave.", {}, "127(4)"),
            ("He stole my phone, worth ₹5,000.", {"taking": "yes"}, "303(2)"),
            ("He snatched a purse from me.", {"taking": "yes"}, "304(2)"),
            ("Someone threatened to ruin my reputation to force me to resign.", {}, "351(2)"),
            (THREAT, {}, "351(3)"),
        ]:
            with self.subTest(s=s):
                self.assertEqual(refs(analyse(s, DAY, answers)), [expected])

    def test_first_day(self):
        for s in ("On 1 July 2024, ", "01/07/2024 ", "2024-07-01 ", "July 1, 2024 "):
            self.assertEqual(refs(analyse(s + HIT)), ["115(2)"])

    def test_followup_resolves_unknowns(self):
        self.assertFalse(refs(analyse(MISSING, DAY, NO_DEF)))
        more = analyse(MISSING, DAY, dict(NO_DEF, injury="ordinary"))
        self.assertIn("means", [x["key"] for x in more["questions"]])
        self.assertFalse(more["items"])
        final = analyse(MISSING, DAY, dict(NO_DEF, injury="ordinary", means="danger", intent="yes"))
        self.assertEqual(refs(final), ["118(1)"])

    def test_multi_issue(self):
        r = analyse(HIT + " " + THREAT, DAY)
        self.assertEqual(refs(r), ["115(2)", "351(3)"])
        self.assertIn("Naresh", r["items"][1]["historical"][0])

    def test_value_threshold(self):
        for value, expected in [
            ("₹4999", "Non-cognizable · Bailable"),
            ("Rs. 5,000", "Cognizable · Non-bailable"),
        ]:
            x = analyse(f"A man stole a wallet worth {value}.", DAY, {"taking": "yes"})
            self.assertIn(expected, x["items"][0]["classification"])

    def test_family_and_civil(self):
        for s, expected, precedent in [
            (EXAMPLES[3][1], "13B", "AS"),
            (
                "I need interim maintenance during pending proceedings under the Hindu Marriage Act.",
                "24",
                "RN",
            ),
            ("My husband abused me and forced me out of our shared household.", "17 and 19", "SA"),
            ("My husband subjected me to domestic violence. I need monetary relief.", "20", "RN"),
            ("I have a civil dispute about an unpaid loan.", "9", ""),
        ]:
            with self.subTest(s=s):
                d = analyse(s)
                self.assertIn(expected, refs(d))
                self.assertFalse(d["criminal"])
                if precedent:
                    self.assertEqual(d["items"][-1]["related"][0]["code"], precedent)

    def test_inactive_and_corrupt_sources_withheld(self):
        for column, val in [
            ("status", "archived"),
            ("original", b"bad"),
            ("edition", "2022-01-01"),
        ]:
            with kb.connect(write=True) as db:
                db.execute("SAVEPOINT change")
                db.execute(f"UPDATE documents SET {column}=? WHERE code='BNS'", (val,))
                with self.assertRaises((SourceError, kb.Problem)):
                    Sources(db).criminal("115(2)")
                db.execute("ROLLBACK TO change")
        with kb.connect(write=True) as db:
            db.execute("SAVEPOINT change")
            db.execute(
                "UPDATE pages SET content='altered' WHERE page=185 AND doc IN (SELECT id FROM documents WHERE code='BNSS')"
            )
            with self.assertRaises(SourceError):
                Sources(db).criminal("115(2)")
            db.execute("ROLLBACK TO change")

    def test_no_provider_and_no_writes(self):
        with (
            mock.patch("socket.socket.connect", side_effect=AssertionError("Network attempted")),
            mock.patch("assistant.knowledge.original", wraps=kb.original) as read,
        ):
            d = analyse(HIT, DAY)
            self.assertTrue(d["criminal"])
            self.assertEqual(read.call_count, 2)

    def test_web_followup(self):
        body = urlencode(
            dict(
                summary=MISSING,
                incident=DAY,
                injury="ordinary",
                means="ordinary",
                intent="yes",
                exception="no",
            )
        )
        p = self.client.post("/cases/", body, content_type="application/x-www-form-urlencoded")
        self.assertContains(p, "115(2)")
        self.assertContains(p, "₹10,000")
        self.assertContains(p, "BNSS · PDF p. 185")
        self.assertContains(p, "Non-cognizable · Bailable")
        self.assertNotContains(p, "118(1)")
        self.assertIn("no-store", p["Cache-Control"])
