"""Independent regression checks for descriptions, denials and source boundaries."""

from unittest.mock import patch
from django.test import SimpleTestCase
from .case_analysis import analyse
from .case_law import PINS
from .case_semantics import Evidence
from .incident_evidence import grievous_intent, possession_change, taking_intent
from .test_cases import DAY, refs

NO_DEF = " No provocation or self-defence."


class EventLanguage(SimpleTestCase):
    def setUp(self):
        # Exercise the factual pathways independently of optional model scores.
        for mock in (
            patch("assistant.hybrid.ranked", return_value=([], [])),
            patch("assistant.case_semantics.interpret", return_value=Evidence()),
        ):
            mock.start()
            self.addCleanup(mock.stop)

    def test_injury_and_purpose_separate(self):
        clause = "He purposely kicked my knee to fracture it. He was unarmed."
        self.assertFalse(refs(analyse(clause + NO_DEF, DAY)))
        self.assertEqual(
            refs(analyse(clause + " The x-ray confirmed a fracture." + NO_DEF, DAY)), ["117(2)"]
        )

    def test_intent_cannot_be_borrowed(self):
        for q in (
            "He intended to break a record. I was later found to have a fracture.",
            "He hit me then someone else managed to fracture it.",
            "She hit my arm. A check showed a fracture.",
            "He struck my jaw but was not intending to break it.",
        ):
            self.assertFalse(grievous_intent(q), q)

    def test_uncertain_medical_results(self):
        for detail in (
            "A fracture was suspected.",
            "An old fracture was found.",
            "A fracture was ruled out.",
            "The injury is unclear.",
        ):
            q = "An unarmed man purposely hit my thumb to fracture it. " + detail + NO_DEF
            self.assertFalse(refs(analyse(q, DAY)), detail)

    def test_disputed_or_incomplete(self):
        for q in (
            "She never purposely elbowed me, causing pain. She used no weapon.",
            "He deliberately elbowed me while unarmed, but there was no intention to hurt me. It hurt.",
            "She deliberately hit my elbow to cause pain. No weapon.",
            "He deliberately struck me with the handle of a large knife. I felt pain.",
            "An unarmed adult hit my arm with no warning. There was a small bruise.",
        ):
            self.assertFalse(refs(analyse(q + NO_DEF, DAY)), q)

    def test_minor_wound_and_minor_patient(self):
        q = "A stranger deliberately sliced my elbow using a sharp razor. It caused a minor skin wound."
        self.assertEqual(refs(analyse(q + NO_DEF, DAY)), ["118(1)"])
        for extra in (
            " I am a minor.",
            " The other person was a 13-year-old.",
            " A child was involved.",
        ):
            self.assertFalse(refs(analyse(q + NO_DEF + extra, DAY)))

    def test_new_action_with_explicit_intent(self):
        q = "An adult purposely elbowed my chest leaving a bruise. No weapon."
        self.assertEqual(refs(analyse(q + NO_DEF, DAY)), ["115(2)"])
        self.assertFalse(refs(analyse(q + NO_DEF, "2023-07-01")))
        self.assertFalse(refs(analyse(q + NO_DEF, DAY, {"intent": "no"})))

    def test_movement_of_property(self):
        q = "He dishonestly carried off my guitar worth Rs 8900 without my consent in the park."
        self.assertEqual(refs(analyse(q, DAY)), ["303(2)"])
        for extra in (
            " I had lent it to him.",
            " He believed it belonged to him.",
            " He also threatened me.",
        ):
            self.assertFalse(refs(analyse(q + extra, DAY)), extra)

    def test_taking_from_person(self):
        q = "She suddenly wrenched my bangle from my wrist dishonestly without my consent."
        self.assertEqual(possession_change(q), "snatch")
        self.assertEqual(refs(analyse(q, DAY)), ["304(2)"])
        self.assertFalse(refs(analyse(q.replace("dishonestly", ""), DAY)))
        self.assertFalse(taking_intent("She grabbed my keys with my consent."))
        self.assertFalse(possession_change("She took my locket by accident."))

    def test_permission_does_not_imply_an_offence(self):
        from .case_discovery import granted_permission

        for text in (
            "We granted the mechanic permission to keep our motorcycle overnight.",
            "The owner authorised a technician to store the computer.",
            "Permission was given for the courier to collect my parcel.",
        ):
            self.assertTrue(granted_permission(text))
            with patch(
                "assistant.hybrid.ranked", side_effect=AssertionError("Unnecessary search")
            ):
                report = analyse(text, DAY)
            self.assertFalse(report.get("items") or report.get("related_sections"))
        self.assertFalse(granted_permission("I never gave him permission to keep the camera."))
        self.assertFalse(granted_permission("He took the box without permission."))

    def test_transaction_not_confession(self):
        q = "The seller tricked us into paying an advance and never intended to deliver the goods."
        r = analyse(q, DAY)
        self.assertTrue(r.get("research_only"))
        self.assertFalse(r["items"])
        self.assertFalse(analyse(q + " I deny the whole allegation.", DAY).get("research_only"))

    def test_research_without_routine_punishment(self):
        for q, sec in (
            ("An adult man requested sexual favours from a female employee.", 75),
            (
                "An adult man used criminal force against a woman intending to outrage her modesty.",
                74,
            ),
            (
                "An adult man followed a woman every day and called her after she told him to stop.",
                78,
            ),
            (
                "A man went onto my private field to intimidate me while I was in possession.",
                329,
            ),
        ):
            with self.subTest(sec=sec):
                r = analyse(q, DAY)
                self.assertFalse(refs(r))
                self.assertIn("BNS section " + str(sec), str(r.get("guides")))
                self.assertFalse(analyse(q, "2022-05-03").get("items"))

    def test_safety_and_authenticity(self):
        q = "An adult man requested sexual favours from a female employee."
        for date, text in (
            ("", q),
            ("2020-03-05", q),
            (DAY, q + " I was a minor."),
            (DAY, q + " This is disputed."),
        ):
            self.assertNotIn("BNS section 75", str(analyse(text, date).get("guides")))
        with patch.dict(PINS["BNS"]["pages"], {"40": "invalid"}):
            r = analyse(q, DAY)
            self.assertFalse(r.get("guides") or r["items"])

    def test_irrelevant_alternative_is_hidden(self):
        fake = dict(code="BNS", doc=1, page=1, body="999. Irrelevant material.", locator="999")
        with patch("assistant.hybrid.ranked", return_value=([fake], ["BM25"])):
            r = analyse(
                "He intentionally punched me while unarmed causing a bruise." + NO_DEF, DAY
            )
        self.assertFalse(r.get("related_sections"))
        self.assertEqual(refs(r), ["115(2)"])
