"""Case understanding contracts. The paraphrase suite uses the real, pinned CPU model."""

import os
from unittest import mock
from urllib.parse import urlencode

import numpy as np
from django.test import SimpleTestCase

from . import case_semantics as language
from .case_analysis import analyse
from .case_graph import workflow
from .case_scenarios import CASE_5, CASE_13, PARAPHRASES, EXTRA, DAY, EXPECTED, WITHHOLD
from .test_cases import OfficialLibraryFixture


class SemanticContracts(SimpleTestCase):
    def test_trace_is_stateless(self):
        graph = workflow()
        self.assertFalse(graph.checkpointer)
        self.assertTrue(
            {"screen", "match_language", "check_facts", "verify_sources"}.issubset(graph.nodes)
        )

    def test_denial_bypasses_encoder(self):
        with mock.patch.object(
            language, "interpret", side_effect=AssertionError("unnecessary model call")
        ):
            result = analyse("He never cut my arm with a knife despite that claim.", DAY)
            self.assertEqual(result["analysis_mode"], "screened")
            self.assertFalse(result["items"])

    def test_model_must_not_assign_facts(self):
        with mock.patch.object(
            language, "interpret", return_value=language.Evidence(("blade",), "model")
        ):
            report = analyse("A witness described a disturbance.", DAY)
            self.assertFalse(report["items"])
            self.assertIn("injury", [q["key"] for q in report["questions"]])

    def test_low_similarity_and_ties(self):
        n = sum(map(len, language.EXAMPLES.values()))
        for score in (0.32, 0.88):
            row = np.zeros(n)
            row[0] = score
            row[-1] = score - 0.01 if score > 0.5 else 0.12
            self.assertFalse(language.supported([CASE_13.lower()], [row]).topics)
        row[0] = 0.99
        self.assertFalse(language.supported(["A knife was on the table."], [row]).topics)

    def test_long_summary_has_bounded_work(self):
        with mock.patch.object(language.semantic, "embed", side_effect=AssertionError("model")):
            self.assertEqual(language.interpret("A full sentence. " * 14).mode, "length")

    def test_broken_embedding_is_not_a_match(self):
        with (
            mock.patch.object(language, "reference_matrix", return_value=np.zeros((35, 384))),
            mock.patch.object(language.semantic, "embed", return_value=np.full((1, 384), np.nan)),
        ):
            self.assertEqual(language.interpret("He punched me.").mode, "unavailable")


class SemanticExamples(OfficialLibraryFixture):
    def check_group(self, cases):
        for n, (text, answers, expected) in enumerate(cases):
            with self.subTest(number=n, expected=expected):
                d = analyse(text, DAY, answers)
                self.assertEqual(
                    d["analysis_mode"],
                    "model",
                    "The pinned local MiniLM model must run for this suite.",
                )
                self.assertEqual([s["section"] for s in d["items"]], [expected])
                item = d["items"][0]
                self.assertEqual(item["code"], "BNS")
                self.assertEqual(item["refs"][-1]["code"], "BNSS")
                for part in EXPECTED[expected]:
                    self.assertIn(part, item["penalty"])
                self.assertTrue(item["quote"])

    def test_equivalent_wording(self):
        self.check_group(PARAPHRASES)

    def test_extra_wording(self):
        self.check_group(EXTRA)

    def test_guards_with_real_model(self):
        for n, (text, date) in enumerate(WITHHOLD):
            with self.subTest(n=n):
                self.assertFalse(analyse(text, date)["items"])

    def test_case_13_and_5_end_to_end(self):
        cards = []
        for summary in (CASE_13, CASE_5):
            response = self.client.post(
                "/cases/",
                urlencode(dict(summary=summary, incident=DAY)),
                content_type="application/x-www-form-urlencoded",
            )
            self.assertContains(response, "MiniLM")
            self.assertContains(response, "118(1)")
            self.assertContains(response, "₹20,000")
            self.assertContains(response, "Cognizable · Non-bailable")
            self.assertContains(response, "BNS · PDF p. 52")
            self.assertNotContains(response, "115(2)")
            report = response.context["report"]
            self.assertIn(language.LABELS["blade"], report["semantic_topics"])
            cards.append(report["items"])
        self.assertEqual(cards[0], cards[1])

    def test_intent_is_required_even_if_topic_matches(self):
        text = "A person cut my forearm with a knife and caused minor pain. No provocation or self-defence."
        d = analyse(text, DAY)
        self.assertFalse(d["items"])
        self.assertIn("intent", [q["key"] for q in d["questions"]])
        self.assertFalse(analyse(text, DAY, {"intent": "no"})["items"])
        self.assertEqual(analyse(text, DAY, {"intent": "yes"})["items"][0]["section"], "118(1)")

    def test_source_checks_still_apply(self):
        from .case_law import SourceError

        with mock.patch("assistant.case_law.Sources.page", side_effect=SourceError("unverified")):
            self.assertFalse(analyse(CASE_13, DAY)["items"])

    def test_semantic_path_changes_matching(self):
        # No prior direct pattern for this physical act. The real encoder is necessary.
        q = "My neighbour purposefully nicked my arm with a blade. There was a small cut. There was no provocation and no self-defence claim."
        self.assertEqual(analyse(q, DAY)["items"][0]["section"], "118(1)")
        with mock.patch.object(language.semantic, "embed", side_effect=OSError("unavailable")):
            d = analyse(q, DAY)
            self.assertEqual(d["analysis_mode"], "unavailable")
            self.assertFalse(d["items"])
            self.assertEqual(analyse(CASE_13, DAY)["items"][0]["section"], "118(1)")

    def test_no_tracing_or_external_calls(self):
        with (
            mock.patch.dict(
                os.environ, {"LANGSMITH_TRACING": "true", "LANGCHAIN_TRACING_V2": "true"}
            ),
            mock.patch(
                "langchain_core.tracers.langchain.LangChainTracer.__init__",
                side_effect=AssertionError("Unexpected tracer"),
            ),
            mock.patch(
                "socket.socket.connect", side_effect=AssertionError("Unexpected network access")
            ),
        ):
            self.assertEqual(analyse(CASE_13, DAY)["analysis_mode"], "model")
