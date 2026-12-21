"""Fictional contact reports, ambiguous accounts and verified source checks."""

from unittest.mock import patch
from urllib.parse import urlencode
from django.test import SimpleTestCase

from .case_analysis import analyse
from .case_law import PINS
from .contact_review import signals
from .event_review import norm
from .research_scope import route
from .short_answers import resolve
from .test_cases import DAY, OfficialLibraryFixture


SUMMARY = (
    "a person try to stalk a girl after aproaching he touched her that girl some how ran "
    "away and also clicked the photo of that person who tryed to touch her"
)
ANSWERS = dict(
    parties="adults", pursuit="repeat", contact="actual", modesty="yes", advance="yes"
)


def cards(report):
    return [
        (g["title"].split()[2], g["refs"][0]["page"])
        for g in report.get("guides", [])
        if g.get("refs")
    ]


class FollowingAndContact(SimpleTestCase):
    def test_report_from_research(self):
        with (
            patch("assistant.knowledge_views.explain_public_passage") as provider,
            patch(
                "assistant.case_semantics.interpret",
                side_effect=AssertionError("Should not need the model"),
            ),
        ):
            for enabled in [True, False]:
                result = self.client.post(
                    "/library/search/",
                    dict(query=SUMMARY, use_ai=True, use_semantic=enabled),
                    content_type="application/json",
                ).json()
                self.assertEqual(result["status"], "review")
                self.assertTrue(result["case"]["safety"])
                self.assertIn("photo", result["answer"])
                self.assertIn("attempted", result["case"]["prompt"])
                self.assertIn("repeatedly", result["case"]["prompt"])
                self.assertFalse(result["sources"] or result["guides"])
            provider.assert_not_called()
            first = analyse(SUMMARY)
            self.assertEqual(
                [i["kind"] for i in first["issues"]], ["following", "touch", "photo"]
            )
            self.assertEqual(
                [i["key"] for i in first["questions"]],
                ["parties", "pursuit", "contact"],
            )
            self.assertTrue(first["date_issue"])
            self.assertFalse(first["items"] or first.get("guides"))

    def test_different_wordings(self):
        for q, kinds in [
            (
                "A stranger followed her home, then tried to touch her.",
                ("following", "touch"),
            ),
            ("A man stalked my friend and grabbed her wrist.", ("following", "touch")),
            ("Someone keeps following me outside college.", ("following",)),
            ("He is monitoring her messages.", ("following",)),
            ("A man was tailing her.", ("following",)),
            ("He keeps contacting me after I told him to stop.", ("following",)),
            ("She was touched on the bus.", ("touch",)),
            ("Someone tried to touch me.", ("touch",)),
            ("A man touched the girl and she took his picture.", ("touch",)),
        ]:
            with self.subTest(q=q):
                self.assertEqual(signals(norm(q)), kinds)
                self.assertTrue(resolve(q)["case"]["safety"])
                r = analyse(q, DAY)
                self.assertIn("parties", [x["key"] for x in r["questions"]])
                self.assertFalse(r["items"] or r.get("guides"))

    def test_not_every_touch_or_follow_is_an_incident(self):
        for q in (
            "I followed her advice.",
            "He touched her phone.",
            "Follow her instructions.",
            "I clicked a photograph of the building.",
            "The man touched the screen.",
            "The stalk of a flower broke.",
            "The school followed the rules.",
        ):
            self.assertFalse(signals(norm(q)), q)

    def test_age_and_date_required_even_with_answers(self):
        for date in ("", "2024-06-30", "2025-02-30", "2098-01-02"):
            r = analyse(SUMMARY, date, ANSWERS)
            self.assertTrue(r["date_issue"])
            self.assertFalse(r.get("guides") or r["items"])
        for parties in ("", "other"):
            self.assertFalse(
                analyse(SUMMARY, DAY, dict(ANSWERS, parties=parties)).get("guides")
            )
        self.assertIn("Earlier", resolve("A man stalked me in 2022.")["heading"])
        self.assertFalse(
            analyse("On 3 May 2023 he followed her home.", DAY, ANSWERS).get("guides")
        )

    def test_child_summary_or_selection_supersedes_adult_answers(self):
        for q in (
            "A man touched a minor girl.",
            "He stalked a 16-year-old girl.",
            "He stalked me when I was 17.",
            "He followed my daughter home. She is under 18.",
        ):
            with self.subTest(q=q):
                self.assertIn("POCSO", str(resolve(q)["guides"]))
                report = analyse(q, DAY, ANSWERS)
                self.assertIn("Special Juvenile Police Unit", str(report["guides"]))
                self.assertFalse(cards(report) or report["items"])
        r = analyse(SUMMARY, DAY, dict(ANSWERS, parties="child"))
        self.assertIn("POCSO", str(r["guides"]))
        self.assertFalse(cards(r) or r["items"])
        self.assertFalse(resolve("He has been following me for 2 years.")["guides"])

    def test_disputed_or_accidental_conduct(self):
        for q in (
            "He never touched her.",
            "He did not stalk me.",
            "He accidentally touched me.",
            "He touched her with her permission.",
            "He was not following me.",
        ):
            self.assertEqual(resolve(q)["heading"], "Clarify what happened")
            r = analyse(q, DAY, ANSWERS)
            self.assertFalse(r.get("guides") or r["items"])
        for q in (
            "Someone tried to touch her.",
            "He followed her only once.",
            "One man followed her and another man touched her.",
            "A man stalked me in London.",
        ):
            self.assertFalse(analyse(q, DAY, ANSWERS).get("guides"), q)

    def test_one_encounter_or_uncertain_contact(self):
        for changes in (
            dict(contact="unclear"),
            dict(pursuit="single", contact="none"),
            dict(pursuit="single", contact="actual", modesty="no", advance="no"),
        ):
            r = analyse(SUMMARY, DAY, dict(ANSWERS, **changes))
            self.assertFalse(r.get("guides") or r["items"])


class ContactSources(OfficialLibraryFixture):
    def test_guides_have_separate_requirements(self):
        with patch(
            "socket.socket.connect", side_effect=AssertionError("Unexpected network")
        ):
            for extra, expected in [
                ({}, [("78", 41), ("74", 40), ("75", 40)]),
                (dict(pursuit="single", advance="no"), [("74", 40)]),
                (dict(pursuit="single", modesty="no"), [("75", 40)]),
                (dict(pursuit="online", contact="none"), [("78", 41)]),
                (dict(pursuit="repeat", contact="attempt", modesty="no"), [("78", 41)]),
            ]:
                r = analyse(SUMMARY, DAY, dict(ANSWERS, **extra))
                self.assertEqual(cards(r), expected)
                self.assertFalse(r["criminal"] or r["items"])
            self.assertEqual(
                cards(
                    analyse(
                        "A man tried to touch her.",
                        DAY,
                        dict(ANSWERS, contact="attempt"),
                    )
                ),
                [("74", 40)],
            )
            self.assertEqual(
                cards(analyse("A man followed her home.", DAY, ANSWERS)), [("78", 41)]
            )

    def test_general_lookup_remains_separate(self):
        self.assertEqual(cards(resolve("What is stalking?")), [("78", 41)])
        # This fixture includes pages but no search index. Check routing separately.
        self.assertIsNone(route("BNS section 78 stalking", None))
        self.assertNotIn(
            "case", resolve("Latest Bombay High Court judgment on stalking")
        )

    def test_changed_pages_block_results(self):
        for page in ("40", "41"):
            with patch.dict(PINS["BNS"]["pages"], {page: "invalid"}):
                r = analyse(SUMMARY, DAY, ANSWERS)
                self.assertFalse(r.get("guides") or r["items"])
                self.assertIn("could not be verified", str(r["notes"]))

    def test_form_steps_and_no_store(self):
        for answers in (
            {},
            dict(parties="adults", pursuit="single", contact="actual"),
            ANSWERS,
        ):
            response = self.client.post(
                "/cases/",
                urlencode(dict(summary=SUMMARY, incident=DAY, **answers)),
                content_type="application/x-www-form-urlencoded",
            )
            self.assertContains(response, SUMMARY)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertNotContains(response, "Possible statutory punishment")
            self.assertContains(response, "original photo")
            if answers == ANSWERS:
                self.assertContains(response, "BNS section 78")
                self.assertContains(response, "BNS section 74")
                self.assertContains(response, "BNS section 75")
            else:
                self.assertNotContains(response, "BNS section 78")
