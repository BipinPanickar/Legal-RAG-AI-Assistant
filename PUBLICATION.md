# Publication review

This source-only release includes 105 files, including the [MIT licence](LICENSE). Local data, weights and generated indexes are excluded.

## Rights and attribution

- Copyright (c) 2026 Bipin Panickar. The MIT License applies only to original project code. Third-party notices and terms remain in effect. External datasets, documents and models are outside this grant.
- No redistribution grant was established for the CSVs, local legal texts or archived material. Keep them private. The optional classifier expects legal_ai/assistant/data/legal_dataset.csv with text and label columns. The original tests assume 53 distinct examples per class across Civil, Criminal, Corporate and Family. A replacement dataset changes evaluation results.
- The [manifest](legal_ai/assistant/sources.json) credits India Code, the Legislative Department and the Supreme Court of India. It supplies links and verification metadata. No official PDFs or extracted library are bundled. The [Supreme Court policy](https://www.sci.gov.in/website-policies/) requires prominent credit, restricts context and excludes third-party material. Check each document and applicable restrictions before reuse. India Code redistribution permission for this collection remains unverified.
- [Dependencies](requirements.txt) are installed separately. Django, LangGraph, LangChain, pypdfium2/PDFium, Pillow, Windows Runtime OCR, NumPy, SciPy, scikit-learn, FAISS, PyTorch, Hugging Face libraries and the Groq SDK retain their respective terms. Review upstream notices before distributing binaries or environments.
- Optional models are [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [MS MARCO cross-encoder](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) and [Qwen2.5](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct). Review each model card and license before obtaining weights. The optional hosted choices for document answers are gpt-oss-120b via Groq and gpt-4.1-mini via OpenAI. The legacy Groq summary defaults to gpt-oss-20b. The AI buttons send the displayed question context and selected extracts to the chosen provider. Use only permitted, anonymised text. No weights or provider credentials are included.
- The JSON files describe release metadata, page checksums, model digests and index layout. Numeric vectors and learned parameters stay local.

## Phase 7 verification

Phase 7 adds checks for reported facts, BNS penalty clauses and citations across PDF pages. The installed Windows project passed 257 tests with its local library, indexes and models. The public source copy passed the 86 tests listed in the README, including 21 Phase 7 decision tests. The remaining 11 Phase 7 tests need the matching official BNS edition. The two runs overlap. These counts describe software checks and do not establish legal accuracy.

## Earlier conversational search verification

The installed Windows project passed 225 tests with its local data and models. The source-only copy passed all 65 tests in the README subset without private documents, training data or provider credentials. These runs share tests. They do not measure legal accuracy. Hosted replies can miss facts, and a quotation can be authentic even when the interpretation is wrong. Check the linked page and current law before using the result.

## Initial release verification (before conversational search)

On Windows with CPython 3.9.18, installed versions satisfied the pinned requirements and pip check passed. Django checks passed. The local suite passed all 181 tests. In a temporary source copy with no project assets, the README subset passed all 42 tests. The full run in that copy reported 143 tests, 16 failures and 10 errors, including class setup failures. Missing library, model, retrieval and topic fixtures affect the results. A fresh package installation was not tested.

A pattern scan found no confirmed embedded credentials in the proposed files. This does not guarantee absence of secrets. The local .env stays excluded. Review the actual staged diff and any separate repository history before publication.

## Exact source snapshot (105 files)

```text
.env.example
.gitignore
Helpers/config.py
LICENSE
PUBLICATION.md
README.md
Start Legal Assistant.cmd
backend/app.py
backend/config.py
backend/create_index.py
backend/rag_pipeline.py
backend/utils.py
frontend/app.py
legal_ai/assistant/__init__.py
legal_ai/assistant/admin.py
legal_ai/assistant/answer_pages.json
legal_ai/assistant/answer_search.py
legal_ai/assistant/case_analysis.py
legal_ai/assistant/case_authority.py
legal_ai/assistant/case_classifier.py
legal_ai/assistant/case_discovery.py
legal_ai/assistant/case_graph.py
legal_ai/assistant/case_law.py
legal_ai/assistant/case_pages.json
legal_ai/assistant/case_reasoning.py
legal_ai/assistant/case_scenarios.py
legal_ai/assistant/case_semantics.py
legal_ai/assistant/case_views.py
legal_ai/assistant/config.py
legal_ai/assistant/contact_review.py
legal_ai/assistant/document_answers.py
legal_ai/assistant/event_review.py
legal_ai/assistant/generation.py
legal_ai/assistant/grounded_ai.py
legal_ai/assistant/hybrid.py
legal_ai/assistant/incident_evidence.py
legal_ai/assistant/incident_help.py
legal_ai/assistant/ipc_mapper.py
legal_ai/assistant/issue_guides.py
legal_ai/assistant/knowledge.py
legal_ai/assistant/knowledge_views.py
legal_ai/assistant/library.py
legal_ai/assistant/local_models.json
legal_ai/assistant/local_reader.py
legal_ai/assistant/management/__init__.py
legal_ai/assistant/management/commands/__init__.py
legal_ai/assistant/management/commands/build_official_index.py
legal_ai/assistant/management/commands/check_groq.py
legal_ai/assistant/management/commands/evaluate_topics.py
legal_ai/assistant/management/commands/import_official.py
legal_ai/assistant/management/commands/rebuild_index.py
legal_ai/assistant/management/commands/verify_library.py
legal_ai/assistant/migrations/0001_initial.py
legal_ai/assistant/migrations/0002_criminalrecord_court_criminalrecord_ipc_sections.py
legal_ai/assistant/migrations/__init__.py
legal_ai/assistant/models.py
legal_ai/assistant/official_index.json
legal_ai/assistant/official_index.py
legal_ai/assistant/pdf_reader.py
legal_ai/assistant/rag_pipeline.py
legal_ai/assistant/research.py
legal_ai/assistant/research_scope.py
legal_ai/assistant/retrieval.py
legal_ai/assistant/short_answers.py
legal_ai/assistant/sources.json
legal_ai/assistant/templates/ask_ai.html
legal_ai/assistant/templates/assistant/chat.html
legal_ai/assistant/templates/assistant/creminal.html
legal_ai/assistant/templates/base_research.html
legal_ai/assistant/templates/case_refs.html
legal_ai/assistant/templates/cases.html
legal_ai/assistant/templates/document.html
legal_ai/assistant/templates/document_reply.html
legal_ai/assistant/templates/incident_help.html
legal_ai/assistant/templates/index.html
legal_ai/assistant/templates/knowledge.html
legal_ai/assistant/templates/research.html
legal_ai/assistant/templates/upload_fields.html
legal_ai/assistant/test_accuracy.py
legal_ai/assistant/test_case_semantics.py
legal_ai/assistant/test_cases.py
legal_ai/assistant/test_contact_review.py
legal_ai/assistant/test_conversation.py
legal_ai/assistant/test_document_answers.py
legal_ai/assistant/test_incident_help.py
legal_ai/assistant/test_knowledge.py
legal_ai/assistant/test_phase5.py
legal_ai/assistant/test_phase6.py
legal_ai/assistant/test_phase7.py
legal_ai/assistant/tests.py
legal_ai/assistant/time_scope.py
legal_ai/assistant/train_model.py
legal_ai/assistant/trained_models.py
legal_ai/assistant/urls.py
legal_ai/assistant/utils.py
legal_ai/assistant/vectors.py
legal_ai/assistant/views.py
legal_ai/legal_ai/__init__.py
legal_ai/legal_ai/asgi.py
legal_ai/legal_ai/settings.py
legal_ai/legal_ai/urls.py
legal_ai/legal_ai/wsgi.py
legal_ai/manage.py
requirements.txt
train_model.py
```
