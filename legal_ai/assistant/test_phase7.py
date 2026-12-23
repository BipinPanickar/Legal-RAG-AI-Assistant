"""Regression and boundary checks for incident review. No external calls."""

from unittest import SkipTest
from unittest.mock import patch

from django.test import SimpleTestCase

from . import case_authority as source, case_reasoning as review, document_answers as answer
from . import grounded_ai as ai, knowledge as kb
from .case_law import PINS
from .time_scope import timing


def plan(*events):
    return dict(
        intent="search", searches=[], observations=[dict(fact=f, evidence=s) for f, s in events]
    )


class Decisions(SimpleTestCase):
    def test_timer(self):
        for t, minutes in [
            ("a day", 1440),
            ("71 hours", 4260),
            ("three full days", 4320),
            ("two weeks", 20160),
            ("240 hours", 14400),
            ("twenty minutes", 20),
            ("3 to 10 days", None),
            ("under 3 days", None),
            ("2.9 days", None),
            ("2 days and 10 hours", None),
            ("eleven days or 3 weeks", None),
            ("zero days", None),
            ("nearly ten days", None),
        ]:
            with self.subTest(t=t):
                self.assertEqual(review.duration(t), minutes)

    def test_price(self):
        for t, value in [
            ("rs. 650", 650),
            ("1,50,000 rupees", 150000),
            ("₹ 5,000", 5000),
            ("inr 7000", 7000),
            ("under ₹5,000", None),
            ("₹200 or ₹350", None),
            ("₹4,99", None),
            ("₹5.5 lakh", None),
            ("₹7k", None),
        ]:
            with self.subTest(t=t):
                self.assertEqual(review.amount(t), value)

    def test_boundary_in_both_directions(self):
        for when, key in [("71 hours", 2), ("72 hours", 3), ("9 days", 3), ("10 days", 4)]:
            r = review.Review(True)
            r.movement({"confinement_duration", "confined_all_exits"}, when)
            self.assertEqual(r.points[-1][1], (f"127({key})",))

    def test_only_grounded_user_words(self):
        text = review.turns(
            "The store was open.\nYou asked me: Was the door locked?\nHe never stole cash."
        )
        for span in ["the door locked", "stole cash", "invented", "store ... a kidnapping", ""]:
            self.assertFalse(review.observations(plan(("theft", span)), text))
        self.assertFalse(review.observations({"observations": [None, {}, {"fact": []}]}, text))
        self.assertFalse(review.supported("the store ... stole cash", text))
        self.assertTrue(review.supported("store ... open", text))

    def test_ordinary_threat_and_denied_death(self):
        f = review.observations(
            plan(("threat_to_alarm_or_compel", "threatened my reputation")),
            "he threatened my reputation. he did not say he would kill me.",
        )
        self.assertNotIn("threat_death_grievous_or_arson", f)

    def test_ambiguous_injury_and_unused_blade(self):
        for f, t in [
            ("bone_or_tooth_fracture", "possible fracture"),
            ("dangerous_means_caused_hurt", "he only carried a knife. i was in pain."),
        ]:
            r = review.Review(True)
            r.injury({f}, t)
            self.assertTrue(r.questions)
            self.assertFalse(r.sentences)

    def test_medical_finding_beats_generic_classification(self):
        p = plan(("bodily_hurt", "he punched me"))
        f = review.observations(p, "he punched me. a scan revealed a fracture.")
        self.assertIn("bone_or_tooth_fracture", f)
        for denied in [
            "it never showed a fracture",
            "the scan showed no fracture",
            "a scan ruled out a fracture",
        ]:
            self.assertNotIn(
                "bone_or_tooth_fracture", review.observations(p, "he punched me. " + denied)
            )

    def test_cannot_upgrade_unrelated_property_damage(self):
        p = plan(("threat_to_alarm_or_compel", "threatened to smash my phone"))
        text = "he threatened to smash my phone. a different person was killed in a crash."
        self.assertNotIn("threat_death_grievous_or_arson", review.observations(p, text))

    def test_omitted_words_in_observation_do_not_require_inventing_a_quote(self):
        p = plan(("gesture_immediate_force", "he casually swung a bat over his head"))
        self.assertNotIn("gesture_immediate_force", review.observations(p, "a bat was found"))
        f = review.observations(p, "he raised a baseball bat. i expected an immediate blow.")
        self.assertIn("gesture_immediate_force", f)

    def test_repeated_contact_differs_from_an_approach(self):
        p = plan(("single_approach_ended", "the man followed her"))
        facts = review.observations(
            p, "the man followed her and kept trying to contact her after she said no."
        )
        self.assertIn("repeated_pursuit_after_refusal", facts)
        self.assertNotIn("single_approach_ended", facts)

    def test_observation_of_intent_is_not_a_second_event(self):
        story = "i paid on a false promise. they never intended to ship the goods."
        r = plan(
            ("deception_induced_payment", "i paid"),
            ("other_offence", "they never intended to ship the goods"),
        )
        self.assertNotIn("other_offence", review.observations(r, story))
        extra = "they never intended to ship the goods and also threatened me"
        r["observations"][1]["evidence"] = extra
        self.assertIn(
            "other_offence", review.observations(r, "i paid on a false promise. " + extra)
        )

    def test_payment_timing(self):
        self.assertEqual(
            review.payment_issue("i paid. the order is late."), "unclear_initial_intent"
        )
        self.assertEqual(
            review.payment_issue("i paid. he initially intended to ship it."), "honest_then_failed"
        )
        self.assertEqual(
            review.payment_issue("i paid on a false promise to ship."), "deception_induced_payment"
        )
        self.assertFalse(review.payment_issue("a promise to play chess."))

    def test_no_forced_offence_for_money_only(self):
        data = plan(("deception_induced_payment", "money"))
        self.assertFalse(
            review.resolve(data, "money", {1: {"id": 1, "code": "COI"}}, timing(""), "Groq", "")
        )

    def test_indefinite_and_prior_incidents(self):
        scope = {1: {"id": 1, "code": "BNS"}}
        data = plan(("theft", "took a bag"))
        r = review.resolve(data, "took a bag", scope, timing(""), "Groq", "")
        self.assertIn("When", r["clarification"])
        for date in ["May 2024", "2024", "2019", "2025 and 2023"]:
            self.assertIsNone(review.resolve(data, "took a bag", scope, timing(date), "Groq", ""))

    def test_linked_force_and_taking_needs_review(self):
        r = review.resolve(
            plan(("theft", "stole"), ("bodily_hurt", "pain")),
            "stole my purse and caused pain. punishment?",
            {1: {"id": 1, "code": "BNS"}},
            timing("", "2025-04-03"),
            "Groq",
            "",
        )
        self.assertTrue(r["clarification"])
        self.assertFalse(r["points"])

    def test_procedure_is_not_replaced_by_criminal_review(self):
        self.assertIsNone(
            review.resolve(
                plan(("theft", "stole a bag")),
                "he stole a bag. how can i report it?",
                {1: {"id": 1, "code": "BNS"}},
                timing("", "2025-04-03"),
                "Groq",
                "",
            )
        )

    def test_omitted_facts_need_two_independent_clues(self):
        for q in (
            "the price is ₹725",
            "she locked the shop on sunday",
            "he never took my bag without asking to keep it",
            "the phone was at home",
            "she did not threaten to kill me",
            "what is stalking?",
        ):
            self.assertFalse(review.explicit_events(q), q)
        for q, event in [
            ("the guard shut him inside. he could not leave.", "confined_all_exits"),
            ("she said she would ruin my business unless i lied.", "threat_to_alarm_or_compel"),
            ("a visitor took his jacket without consent to sell it.", "theft"),
            ("someone struck him. his shoulder was sore.", "bodily_hurt"),
        ]:
            self.assertIn(event, review.observations({"searches": []}, q))

    def test_no_automatic_sentence(self):
        r = review.Review(False)
        r.evaluate({"gesture_immediate_force"}, "a raised stick")
        self.assertEqual([p[1] for p in r.points], [("130",)])
        self.assertFalse(r.sentences)

    def test_missing_time_withholds_precise_penalty(self):
        r = review.Review(True)
        r.movement({"confined_all_exits"}, "for a long time")
        self.assertFalse(r.sentences)
        self.assertIn("How long", r.questions[0])

    def test_community_service_conditions(self):
        f = {"theft", "first_conviction", "property_or_value_returned", "stolen_value"}
        for amount, returned, phrase in [
            (4999, "returned", "below ₹5,000"),
            (5000, "returned", "outside it"),
            (4000, "never returned", "Without either"),
        ]:
            r = review.Review(True)
            r.property(f, f"first conviction. item was {returned}. worth ₹{amount}")
            self.assertIn(phrase, r.points[-1][0])

    def test_missing_pins_fail_closed(self):
        with patch.object(source, "Sources") as reader, patch.object(kb, "connect"):
            reader.return_value.page.side_effect = source.SourceError()
            with self.assertRaises(kb.Problem):
                source.attach([("claim", ("118(1)",))], 1)


class OfficialReview(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.doc = next((d["id"] for d in kb.catalogue(True) if d["code"] == "BNS"), None)
        if not cls.doc:
            raise SkipTest("Official BNS PDF not installed")

    def query(self, q, *events, prior=""):
        with patch.object(ai, "complete", return_value=plan(*events)) as provider:
            result = answer.respond(
                dict(question=q, prior=prior, provider="groq", send=True, incident="2025-02-06")
            )
        self.assertEqual(provider.call_count, 1)
        self.assertEqual(result["modes"], ["incident-review"])
        return result

    def test_every_clause_matches_exact_pdf_page(self):
        with kb.connect() as db:
            reader = source.Sources(db)
            for key in source.CLAUSES:
                rows = list(source.excerpts(reader, key))
                self.assertTrue(rows)
                for row in rows:
                    self.assertIn(row["text"], reader.page("BNS", row["page"])[0])
                    self.assertEqual(row["doc"], self.doc)

    def test_second_page_cannot_be_dropped(self):
        with patch.dict(PINS["BNS"]["pages"], {"107": "invalid"}):
            with self.assertRaises(kb.Problem):
                source.attach([("definition", ("351(1)",)), ("claim", ("351(3)",))], self.doc)
        with self.assertRaises(kb.Problem):
            source.attach([("wrong file", ("114",))], self.doc + 1)

    def test_splits_and_neighboring_sections(self):
        for k, pages, forbidden in [
            ("351(3)", [106, 107], "(4) Whoever"),
            ("118(1)", [51, 52], "(2) Whoever"),
            ("127(3)", [54], "(4) Whoever"),
            ("131", [56], "132."),
            ("304(2)", [89], "305."),
            ("318(4)", [96], "319."),
        ]:
            pts, rows = source.attach([("statement", (k,))], self.doc)
            self.assertEqual([s["page"] for s in rows], pages)
            self.assertEqual(pts[0]["evidence"], list(range(1, len(pages) + 1)))
            self.assertNotIn(forbidden, " ".join(s["text"] for s in rows))

    def test_context_and_separate_threat(self):
        data = self.query(
            "She kicked me. I felt pain. Later she threatened to kill me.",
            ("bodily_hurt", "I felt pain"),
            ("threat_to_alarm_or_compel", "threatened to kill me"),
            prior="What is the punishment?\nYou asked me: Was there a weapon?",
        )
        self.assertEqual([s["page"] for s in data["sources"]], [51, 51, 51, 106, 106, 107])
        self.assertIn("Do not add", data["warning"])
        self.assertNotIn("weapon", str(data["sources"]))

    def test_clarify_initial_intent(self):
        r = self.query(
            "I paid a deposit but the goods were never shipped. Punishment?",
            ("deception_induced_payment", "paid a deposit"),
        )
        self.assertIn("intended", r["clarification"])
        self.assertFalse(any("318(4)" in s["label"] for s in r["sources"]))

    def test_honest_nonperformance_no_penalty(self):
        r = self.query(
            "I paid. He honestly planned to ship but his factory closed. Punishment?",
            ("deception_induced_payment", "I paid"),
        )
        self.assertIn("civil", r["points"][-1]["statement"])
        self.assertEqual([s["page"] for s in r["sources"]], [95, 96])

    def test_wrong_provider_locator_ignored(self):
        r = self.query(
            "He shook a stick to make me expect an immediate blow. What penalty?",
            ("gesture_immediate_force", "shook a stick"),
        )
        self.assertEqual([s["label"] for s in r["sources"]], ["Section 130", "Section 131"])
        self.assertIn("3 months", r["points"][-1]["statement"])

    def test_known_negative_facts_when_planner_requests_more(self):
        q = "He approached her once. She declined, he left and never contacted her again. Is this stalking?"
        with patch.object(
            ai, "complete", return_value=dict(intent="clarify", observations=[], searches=[])
        ):
            r = answer.respond(dict(question=q, incident="2025-02-06", provider="groq", send=True))
        self.assertEqual([s["label"] for s in r["sources"]], ["Section 78(1)"])
        self.assertFalse(r["clarification"])

    def test_followup_after_empty_planner_output(self):
        with patch.object(
            ai, "complete", return_value=dict(intent="clarify", observations=[], searches=[])
        ):
            r = answer.respond(
                dict(
                    question="He kicked me and caused pain.",
                    incident="2025-02-06",
                    prior="What punishment?\nYou asked me: Did he threaten to kill you?",
                    provider="groq",
                    send=True,
                )
            )
        self.assertEqual(
            [s["label"] for s in r["sources"]], ["Section 114", "Section 115(1)", "Section 115(2)"]
        )

    def test_single_contact_no_sentence(self):
        r = self.query(
            "He asked once, she declined and he left. Was it stalking? Penalty?",
            ("single_approach_ended", "asked once"),
        )
        self.assertEqual([s["label"] for s in r["sources"]], ["Section 78(1)"])

    def test_no_generic_penalty_on_loose_bns_match(self):
        s = "The court may impose a fine of five hundred rupees."
        row = dict(id=1, code="BNS", text=s, label="Section 331")
        raw = dict(status="answered", points=[dict(source=1, statement=s, quote=s)])
        with (
            patch.object(ai, "complete", return_value=plan()),
            patch.object(answer.search, "retrieve", return_value=([row], [])),
            patch.object(answer.search, "recheck"),
            patch.object(ai, "compose", return_value=raw),
        ):
            r = answer.respond(
                dict(question="There was a dispute in 2025. What fine?", send=True, provider="groq")
            )
        self.assertFalse(r["points"])
