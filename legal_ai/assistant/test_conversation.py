"""The model proposes searches and line ranges. The local library owns all source text."""

from unittest import SkipTest
from unittest.mock import patch

from django.test import SimpleTestCase

from . import grounded_ai as ai, knowledge as kb, document_answers as da

QUESTION = "What if police refuse to register my FIR?"
OPTIONS = {"provider": "groq", "send": True}
NO_EVIDENCE = dict(status="insufficient", points=[], clarification="")


class Evidence(SimpleTestCase):
    def setUp(self):
        self.sources = [
            dict(
                id=1,
                code="",
                label="",
                kind="Book",
                text=("First recorded condition. " * 21 + "Last condition."),
            )
        ]

    def test_text_reconstructed_without_edits(self):
        for text in (
            self.sources[0]["text"],
            "Some text, " * 45 + "a little more.",
            "A" * 460,
            "Still intact.",
        ):
            self.assertEqual(" ".join(ai.evidence_lines(text)), text)

    @patch.object(ai, "complete")
    def test_explanation_uses_only_local_words_for_quotation(self, mock):
        mock.return_value = dict(
            status="answered",
            points=[
                dict(
                    source=1,
                    first=1,
                    last=2,
                    statement="Check the recorded conditions.",
                    quote="untrusted",
                )
            ],
        )
        result = ai.compose("groq", dict(question="What are the terms?"), self.sources)
        self.assertEqual(
            da.verified_points(result, self.sources)[0]["quote"], self.sources[0]["text"]
        )
        self.assertNotIn("untrusted", str(result))
        self.assertEqual(
            set(mock.call_args.args[2]["excerpts"][0]), {"id", "code", "kind", "label", "lines"}
        )

    @patch.object(ai, "complete")
    def test_bad_ranges_do_not_fall_back_to_forged_quote(self, mock):
        for source, first, last in [
            (2, 1, 1),
            (0, 1, 1),
            (1, False, 1),
            (1, 2, 1),
            (1, -1, 1),
            (1, 1, 20),
            (True, 1, 1),
        ]:
            mock.return_value = dict(
                status="answered",
                points=[
                    dict(
                        source=source,
                        first=first,
                        last=last,
                        statement="Check the terms.",
                        quote="First recorded condition.",
                    )
                ],
            )
            result = ai.compose("groq", {}, self.sources)
            self.assertEqual(da.verified_points(result, self.sources), [])

    def test_no_requests_for_personal_details(self):
        for value in (
            "What is your address?",
            "What is their name?",
            "Can you provide your phone number?",
            "What is your Aadhaar number?",
            "Tell me your name.",
            "Which section 123 applies?",
        ):
            self.assertEqual(da.safe_question(value), "")

    @patch.object(ai, "complete")
    def test_opening_research_and_ai_makes_no_external_requests(self, mock):
        main = self.client.get("/")
        self.assertContains(main, 'id="askDirect"')
        self.assertContains(main, "Groq receives your question")
        self.assertContains(main, 'action="/library/search/"')
        self.assertContains(main, "/ask-ai/answer/")
        for page in (main, self.client.get("/ask-ai/")):
            self.assertContains(page, "function renderDocumentReply")
        mock.assert_not_called()

    def test_same_number_different_deadline_action(self):
        text = "The application shall be signed within three days by the applicant."
        doc = [dict(text=text, code="", label="")]
        claim = dict(
            source=1, statement="The application must be approved within three days.", quote=text
        )
        self.assertIsNone(da.checked_point(claim, doc))
        claim["statement"] = "The application must be signed within three days."
        self.assertIsNotNone(da.checked_point(claim, doc))


class Understanding(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not {"BNS", "BNSS", "COI"}.issubset({d["code"] for d in kb.catalogue(True)}):
            raise SkipTest("Official snapshots unavailable")

    @patch.object(ai, "complete")
    def test_known_short_question_also_gets_interpreted(self, mock):
        mock.side_effect = [dict(intent="search", searches=[]), NO_EVIDENCE]
        da.respond(dict(question=QUESTION, **OPTIONS))
        self.assertEqual([call.args[3] for call in mock.call_args_list], [ai.PLAN, ai.ANSWER])
        self.assertEqual(mock.call_args_list[0].args[2]["question"], QUESTION)

    @patch.object(ai, "complete")
    def test_translated_topic_beats_wrong_model_number(self, mock):
        mock.side_effect = [
            dict(
                intent="search",
                searches=[
                    dict(code="BNSS", keywords="police refusal FIR complaint", locator="154")
                ],
            ),
            NO_EVIDENCE,
        ]
        out = da.respond(
            dict(question="Unhone meri shikayat nahi likhi, ab kya karu?", **OPTIONS)
        )
        leads = [s for s in out["sources"] if s["code"] == "BNSS" and s["label"] == "Section 173"]
        self.assertTrue(any("by post, to the Superintendent" in s["text"] for s in leads))
        self.assertTrue(any("Magistrate" in s["text"] and s["page"] == 70 for s in leads))
        self.assertFalse(out["points"])

    @patch.object(ai, "complete")
    def test_ask_a_factual_question_without_sending_excerpts(self, mock):
        mock.return_value = dict(
            intent="clarify", searches=[], clarification="What happened when you met?"
        )
        data = da.respond(dict(question="I have a problem with someone", **OPTIONS))
        self.assertEqual(data["clarification"], "What happened when you met?")
        self.assertFalse(data["sources"])
        self.assertFalse(data["points"])
        self.assertEqual(mock.call_count, 1)

    @patch.object(ai, "complete")
    def test_an_incident_label_does_not_force_a_charge(self, mock):
        mock.return_value = dict(
            intent="clarify", searches=[], clarification="What did the other person do?"
        )
        data = da.respond(dict(question="My complaint is about assault.", **OPTIONS))
        self.assertEqual(data["clarification"], "What did the other person do?")
        self.assertFalse(data["points"])
        self.assertEqual(mock.call_count, 1)

    @patch.object(ai, "complete")
    def test_vague_harm_needs_details_even_if_planner_suggests_a_law(self, mock):
        mock.return_value = dict(
            intent="search", searches=[dict(code="BNS", locator="130", keywords="assault")]
        )
        out = da.respond(dict(question="I got assulted by a frnd, what to do?", **OPTIONS))
        self.assertIn("say or do", out["clarification"])
        self.assertFalse(out["points"])
        self.assertEqual(mock.call_count, 1)
        self.assertFalse(da.missing_conduct("I got assaulted and he pushed me."))
        self.assertFalse(da.missing_conduct("I was assaulted. How do I file a police complaint?"))

    def test_no_automatic_application_of_the_law(self):
        evidence = "The rule covers intentional harm."
        claim = dict(
            source=1, statement="This matches the conduct you described.", quote=evidence
        )
        self.assertIsNone(da.checked_point(claim, [dict(text=evidence, label="", code="")]))

    @patch.object(ai, "complete")
    def test_external_trivia_stops_early(self, mock):
        mock.return_value = dict(intent="outside", searches=[], clarification="")
        data = da.respond(dict(question="What is the capital of France?", **OPTIONS))
        self.assertEqual(data["status"], "insufficient")
        self.assertFalse(data["sources"])
        self.assertEqual(mock.call_count, 1)

    @patch.object(ai, "complete")
    def test_followup_context_is_passed_but_not_made_evidence(self, mock):
        mock.side_effect = [dict(intent="search", searches=[]), NO_EVIDENCE]
        r = da.respond(dict(question="And if they still say no?", prior=QUESTION, **OPTIONS))
        self.assertFalse(r["points"])
        for call in mock.call_args_list:
            self.assertEqual(call.args[2]["previous_question"], QUESTION)
        self.assertNotIn(QUESTION, str(mock.call_args.args[2]["excerpts"]))

    @patch.object(ai, "complete")
    def test_fixed_reference_skips_search_planning(self, mock):
        mock.return_value = NO_EVIDENCE
        da.respond(dict(question="Explain Article 21 of the Constitution", **OPTIONS))
        self.assertEqual(mock.call_count, 1)
        self.assertIs(mock.call_args.args[-1], ai.ANSWER)

    @patch.object(ai, "complete")
    def test_negated_outcomes_are_preserved_for_the_model_without_rank_boost(self, mock):
        mock.side_effect = [dict(intent="search", searches=[]), NO_EVIDENCE]
        prior = "I got assulted by a frnd. What do I do?\nYou asked me: What exactly did the person say or do, and was anyone physically hurt?"
        for_query = "She deliberately slapped me on the cheek in August 2025. It hurt, but there was no fracture and no weapon. What facts matter under the law?"
        data = da.respond(dict(question=for_query, prior=prior, **OPTIONS))
        labels = [s["label"] for s in data["sources"]]
        self.assertEqual(labels[0], "Section 115")
        self.assertIn("Section 114", labels)
        self.assertNotIn("Section 117", labels)
        self.assertEqual(mock.call_args.args[2]["question"], for_query)

    def test_reported_injury_remains_searchable(self):
        r = da.respond(
            dict(
                question="He punched me. The doctor confirmed a fracture, but no weapon was used."
            )
        )
        self.assertIn("Section 117", [s["label"] for s in r["sources"]])

    def test_physical_contact_in_noun_form(self):
        reply = da.respond(dict(question="It was a slap that hurt but no weapon was used."))
        self.assertIn("Section 115", [s["label"] for s in reply["sources"]])

    @patch.object(ai, "complete")
    def test_local_disclosure_does_not_call_provider(self, mock):
        data = da.respond(dict(question=QUESTION, send=False, provider="groq"))
        self.assertTrue(data["sources"])
        mock.assert_not_called()
