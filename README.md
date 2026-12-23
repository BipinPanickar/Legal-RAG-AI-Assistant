# Legal RAG AI Assistant

**Research prototype for Indian law. It does not replace professional legal advice.** Verify every citation against the applicable official edition and consult a qualified lawyer before acting.

Searching a statute by everyday language can miss the relevant provision. This single-user Django app helps readers find candidate provisions, inspect the original page and distinguish retrieved evidence from generated summaries. It also offers guided incident analysis and a separate family law notes catalogue.

## Architecture and data flow

1. **Ingest** approved PDFs through the local library or import a verified release. PDFium extracts page text in a separate process. Windows OCR can help with scans. LangChain splits text into overlapping search fragments with page references.
2. **Store** originals, extracted pages, revisions and fragments in a dedicated SQLite library. Django uses a separate application database.
3. **Retrieve** by provision or by SQLite FTS5 and BM25. Optional MiniLM vectors and a cross-encoder refine relevance. The notes catalogue has its own FAISS index and optional scikit-learn topic classifier.
4. **Present** excerpts, page links and selected reviewed explanations. Case Analysis uses a LangGraph workflow. Optional local models, Groq and OpenAI have different roles and privacy boundaries, described below. Local research works without a provider key.

## License and publication limits

Copyright (c) 2026 Bipin Panickar. The [MIT License](LICENSE) covers the author's original code only. Third-party components retain their copyright notices and licenses. External datasets, legal documents, model weights and hosted services remain subject to their own terms.

This source-only release includes reference links and verification metadata. Obtain any required documents and models separately under applicable permissions. The private training CSV is excluded, so the optional topic classifier and its evaluation are unavailable on a fresh checkout. See [Publication notes](PUBLICATION.md) for attribution and test coverage.

## Installation and first run

This source release omits the populated library, datasets, indexes and model weights. Use an isolated Windows workstation with CPython 3.9.18 and SQLite FTS5 to reproduce the development environment. This is a legacy runtime for local evaluation only. Package installation requires network access or a prepared wheel cache.

```powershell
py -3.9 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python -m pip check
if (!(Test-Path .env)) { Copy-Item .env.example .env }
& $python legal_ai/manage.py migrate
& $python legal_ai/manage.py check
& $python legal_ai/manage.py runserver 127.0.0.1:8000 --noreload
```

Open [Research](http://127.0.0.1:8000/). Keep external AI providers and admin disabled for offline use. Set a unique local DJANGO_SECRET_KEY in .env. Start with a permitted, non-sensitive PDF or follow [Source release](#source-release) to populate official search. Edition-specific answers need the matching PDFs. See [Publication notes](PUBLICATION.md) for exclusions and attribution.

## Evaluation and testing

Run the [local checks](#local-checks) from the repository root. For the 86 tests verified without project data or weights, run the following command. The broader suite covers language interpretation, retrieval boundaries, citations, privacy and provider fallbacks. Some tests depend on local assets. The optional topic evaluation uses five-fold cross-validation on a private CSV and reports abstentions separately. It cannot measure the correctness of legal conclusions.

```powershell
& $python legal_ai/manage.py test assistant.tests.Privacy assistant.tests.Web assistant.tests.Summaries assistant.test_knowledge assistant.test_document_answers.Integrity assistant.test_document_answers.Upload assistant.test_conversation.Evidence assistant.test_phase7.Decisions --noinput
```

The full suite below requires the installed official release, local models, indexes and the original classifier CSV. Expect failures in a source-only checkout.

## Known limitations

Coverage is selective and frozen by edition. English OCR, ranking, incident interpretation and generated summaries can all be wrong. Search does not check subsequent treatment. The app lacks multi-user isolation and encrypted storage. Never enter confidential or identifying information. Using an external AI provider can transmit selected content and incur charges.

## Start

Double-click **Start Legal Assistant.cmd** and open [Research](http://127.0.0.1:8000/). If the app is already running, just open the link. Alternatively run this in the project terminal.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py runserver 127.0.0.1:8000 --noreload
```

Only run one instance. Keep it on 127.0.0.1. This development app has no per-user authentication or encrypted storage. Anyone with access to this local server can view and manage its entire library. Use a trusted workstation. Do not upload privileged files, restricted judgments, client records or books without appropriate permission.

## Ask AI

On [Research](http://127.0.0.1:8000/), type an anonymised situation and click **Ask Groq** for a direct explanation. **Search library** keeps the question on the computer. Use [Ask AI](http://127.0.0.1:8000/ask-ai/) to choose a different provider, include an incident date or review sharing an uploaded document. Both AI screens use the same process for a question about a provision, a judgment or an anonymised event. Research and Case Analysis can copy a question to this screen for review. The document viewer can preselect its active edition. Opening the screen does not send a question to a model.

1. Select all active official editions or choose a single active document. For example, ask “What does Article 21 of the Constitution protect?” For a specific PDF, select it and ask “What does PDF page 3 say about this issue?” Include the date of an incident if known.
2. **Search locally** shows matching text without contacting either provider. Exact headings, local topic references and BM25 are available. The optional meaning search uses local MiniLM for official documents.
3. For an AI explanation, check the text and selected provider before clicking **Ask Groq** or **Ask OpenAI**. A separate checkbox is required on every request that shares text from a locally uploaded edition. Uploads are excluded from all-official searches.
4. Open the reference below a paragraph for its supporting quotation and page link. **All retrieved passages** shows the longer extracts. **Ask a follow-up** includes the earlier messages shown on screen, including any request for clarification. Review that context before sending. **Start over** clears the form.

### Phase 7 · Incident review with local BNS checks

In **Ask AI** or **Ask Groq**, include the date, what actually happened, any injury, the duration or value where relevant, and whether you want the possible punishment. For example, ask “In May 2025 someone deliberately locked me in a room for six hours without authority. I could not leave. Which provision and possible punishment should I check?” Read the answer, expand each reference and check the full official page. If something is missing, answer the clarification in the same conversation.

When the response says **Incident review with local BNS checks**, the chosen model proposed facts. The app checks spans and selected wording in the account, then uses local explanations and statutory ranges. It checks the active official edition, original PDF, page hashes and exact clause boundaries. A paragraph can cite more than one page. This path avoids a second request to generate a penalty. In ordinary open-ended BNS search the app suppresses free-form penalty statements when the incident review cannot support them. Exact lookups and other document questions still use the general document workflow.

Coverage includes selected cases involving bodily hurt, a threatening gesture, restrictions on movement, theft or snatching, intimidation, stalking and deception inducing payment. Dates, the injury and its cause, repeated conduct, the timing of intent, the value of property and the duration of confinement can change the result. Multiple issues are separate leads. Never total their maximum terms.

Interpretation is fallible. Denials, mixed languages, ambiguous amounts, multiple actors, changed accounts and special laws may need separate review. The installed text is an edition snapshot, not a complete history of amendments. Verify the law on the incident date with a qualified lawyer. These checks neither determine guilt nor predict a sentence. The separate **Case Analysis** workflow still runs locally.

To run the new offline checks with the official library installed, use the following command.

```powershell
& $python legal_ai/manage.py test assistant.test_phase7 --noinput
```

### Provider setup and privacy

Configure either `GROQ_API_KEY` (Groq, `openai/gpt-oss-120b`) or `OPENAI_API_KEY` (OpenAI, `gpt-4.1-mini`) in your private `.env` and restart the app after changing keys. A key makes a provider selectable. It does not guarantee quota or access. No new provider or key is needed for local search.

Each AI submission can make up to two requests to the chosen provider. For an open question the model first suggests search terms or asks for a missing fact. Exact section and page lookups can skip that step. The search step sends the question, the displayed earlier messages, any incident date and the available official document names or a generic upload label. The app searches locally within the chosen scope. The answer step sends the question context and numbered extracts with their reference labels. The model explains the findings and selects supporting lines. The server copies the quoted text directly from the selected passages and checks that the source is still active. It does not verify the full meaning of the generated explanation. A local preview can differ from the AI selection. No whole PDF file is uploaded, but the extracts can include most or all of a short document. API charges and provider data-handling policies may apply. Never use confidential information. The automatic contact and identifier checks are incomplete. Obtain permission and anonymise material first. The app does not store a conversation history or silently retry with another provider.

### Interpreting a response

The app checks quotations against stored page text, checks the active source and links to the local PDF page. These checks cannot prove every interpretation. A partial answer may omit important conditions or exceptions. A request can return only passages when the model is unavailable, the evidence is weak or a quotation fails verification. Inspect the actual PDF for extraction errors, current applicability and later changes. A question about a long PDF uses a selection of passages and cannot guarantee complete coverage. For structured incident checks use **Case analysis**. No generated answer establishes guilt or predicts punishment.

## Research

- **Research** searches active PDFs. Try "Article 21", "Section 13B HMA", "Section 173 BNSS", "Rajnesh v Neha disclosure of assets and liabilities" or a distinctive phrase. Specify the Act with a section number. To compare provisions, search them separately. Select a document to narrow the search.
- Select **Compare original page** to view a rendered PDF page next to its extraction, change pages or enlarge the image. Document dates refer to editions or decisions. A page number counts PDF pages including front matter.
- **Rank by meaning** combines independent keyword and meaning searches across official sources. When the scope includes personal uploads, the separate search for local documents uses a text shortlist. Exact provision lookups bypass reranking. The first model load can take a few minutes. Search falls back to keywords if the model is unavailable.
- **Optional passage summary** applies to Search library only. **Add a Groq AI summary** is optional. It requires an internet connection, a valid key and quota. For this summary, only a top passage from an eligible Act or the Constitution goes to Groq. The separate Ask Groq button uses the question and selected text as described above. With this summary option, your query, judgments and local uploads are excluded. The selected topic may be apparent to the provider. A validation or provider error leaves local results available.
- **Family law notes** preserves the previous 21 curated summaries, optional topic prediction and separate AI summary of a public note. This independent set does not track PDF archive status. Its topic score is not a measure of legal accuracy.

### Everyday questions

Leave **All active documents** selected. For some questions, Research now shows a short explanation above the official passage. For other questions it asks you to choose a more precise topic or shows only matching passages. Always check the edition, scope and full page before relying on an answer.

| Try asking | What to expect |
| --- | --- |
| What is my right to life? | An explanation linked to Article 21 |
| What if the police refuse to register my FIR? | A summary of BNSS 173, including a link to the continuation page |
| Can WhatsApp messages be used as evidence? | A link to the conditions in BSA 63 |
| Can I get maintenance? | A choice of starting points, since the applicable Act and stage matter |
| Someone stole my phone. What do I do? | A link to the government handset service and a question about how it was taken |
| I got assulted by a frnd. What to do? | Safety information and a button to clarify what happened |

Use **Continue in Case Analysis** to pass an incident to the local case form. The original wording stays out of the web address. The app uses common English terms and spelling variants. Selecting **Rank by meaning** can help recognise further incident descriptions with local MiniLM. If it misses one, open **Case Analysis** directly. A typed provision, judgment or selected document takes priority. The government support links open external sites only when clicked. Never enter personal details in this app.

**In simple words** uses locally written explanations of selected provisions. It checks the official PDF, displayed passage and referenced pages against the installed edition and the checksums in `assistant/answer_pages.json`. Review the explanation and update the checksums when changing the edition or text extraction. The optional Groq summary is separate. An incident sent to Case Analysis never needs Groq.

### Phase 5 · Check context and sources

After a search, **Ask a follow-up** keeps the earlier wording visible and sends both parts together to this local server. Use **Drop earlier context** or **Clear** to start a different question. **Ask Groq** sends the visible question and earlier context to Groq. The application keeps no saved conversation or automatic memory across tabs. Avoid identifying details. Each combined search must fit within 1,500 characters.

Try these examples with **All active documents** selected.

- Search for “What is the punishment for theft?” and then ask “What if it happened in 2022?” The historical question should lead to IPC research, without assigning a BNS punishment. “Compare IPC 379 with BNS 303” gives a limited cross-reference for ordinary theft. There is no general conversion table. Earlier proceedings, dates near July 2024, future dates and conflicting dates need separate checks.
- A request for the latest Bombay High Court judgments points to official search services. It cannot check later treatment or retrieve live decisions. The cheque dishonour and Maharashtra possession guides are external starting points. Check the cited sources, applicable version, location and exceptions. These Acts have not been added to the local collection.
- Try “Mera phone chori ho gaya”, “मेरा फोन चोरी हो गया” or “माझा मोबाईल चोरीला गेला”. The app suggests an event for confirmation. It does not translate arbitrary text. A description of a lost phone alone cannot establish theft.

## Case analysis

Open [Case analysis](http://127.0.0.1:8000/cases/). Describe one incident in India without identifying details. Use English or a short supported Hindi, Marathi or Hinglish phrase. Outputs and detailed follow-up questions are in English. Select **Unarmed hurt** for a fictional example or **Missing details** to see follow-up questions. Enter a date in the form or in the summary (Indian numeric dates are day first). Choose **Analyse case**, clarify the facts you know and select **Update analysis**. Changing the summary clears old clarifications. **Start over** clears the form.

Read the inferred facts and correct any errors. The results are research leads for review by an Indian lawyer. They cannot determine guilt, sentence, arrest or release. For criminal issues read the extracted punishment clause and compare the original BNS pages with the First Schedule of the BNSS. Check the provision as in force on the relevant date, local variations, defences, special laws and subsequent decisions. Do not combine the displayed maximum penalties.

| Coverage | Research paths |
| --- | --- |
| Physical harm and force | BNS 115(2), 117(2), 118(1), 118(2) and 131. Check sections 114, 116, 129 and 130 where relevant. |
| Movement | 126(2), 127(2), 127(3) and 127(4). Duration affects the confinement entry. |
| Property | 303(2) and 304(2). Check the theft proviso, property value, restitution and prior convictions. |
| Threats | 351(2) and 351(3). Check the nature and purpose of the threat. |
| Civil and family | CPC 9 for jurisdiction only, Hindu Marriage Act 13B and 24, and selected domestic violence remedies. |

### Following and physical contact

Try “A man followed her home and tried to touch her. She got away and took a photo.” Choose **Continue in Case Analysis**. Check the date and ages, whether the approach was repeated despite disinterest or involved electronic monitoring, and whether contact actually occurred. Keep the photo private. Do not upload it here.

This guided check uses short English wording patterns and explicit answers. It cannot verify a photograph, determine age, infer intent or decide guilt. A single approach alone does not establish stalking. For the supported adult scenario, relevant answers can bring up BNS sections 78, 74 or 75(1)(i) as separate research leads on verified PDF pages 40–41. No penalties are assigned. A possible child case needs specialist help and a separate check of reporting duties. The POCSO reference is external.

### Reviewing a complex incident

For example, enter “My neighbour entered my house without permission, damaged my television and threatened to kill me.” Enter the date separately. For an incident on 10 August 2025 the form should separate entry, property damage and threats. Review each factual question and the original BNS pages. These are research leads only. Combinations involving force and taking, disputed actions or multiple actors can require separate accounts. Do not add penalties together.

For a recognised regional phrase, confirm the **event** before choosing any detailed facts. Missing details such as intent, injury, value or permission are left for the user. Do not confirm if the label is wrong. Instead edit the summary. Contradictions, mixed language and supporting details can be missed. Prefer a precise English description for complex matters.

The local workflow uses the shared date checks in `time_scope.py` and language cues in `event_review.py` alongside the existing rules and MiniLM. Local issue leads check the active edition, original PDF and page fingerprints before display. `issue_guides.py` also contains separately labelled external references. Those links open only on request. They are not revalidated online during a question.

### How the language check works

Select **Forearm injury** to try the wording from Case 13. Change “cut my forearm” to “cut me on the forearm” and resubmit with the same date. Both should suggest checking BNS 118(1), with the same clause on PDF pages 51–52 and the same schedule entry. Edit the summary to remove the intention and the form should ask a follow-up question.

LangGraph runs a local workflow for each submission. A brief, generic report of an assault can go straight to clarification without loading MiniLM. It screens for denials, accidents and other limits, matches short sentences to fictional event descriptions with the cached Hugging Face MiniLM model, checks supporting details and asks about missing facts. Only the source verification step can attach a provision with a punishment. The subsequent search can add reading suggestions. It checks active official editions, the original PDF hash and normalised page hashes in `case_pages.json`. The BNS provides the punishment wording. The BNSS schedule supplies the central procedural classifications. Missing or changed sources withhold affected results.

The language model can help recognise cutting injuries, blows, confinement, obstruction, taking property and threats. Theft and snatching share a similarity group and are separated using evidence of how the property was taken. The model does not supply facts about intent, select punishments or perform an unrestricted search of Indian law. Family and civil paths still rely on explicit wording. Older IPC decisions are historical comparisons only. Check each decision's later treatment separately.

This workflow uses neither Groq nor remote model downloads. It loads the pinned CPU model on first use, which can take a few minutes. Only the reference vectors and the model are reused. There is no LangGraph checkpoint, case history or LangSmith tracing. If MiniLM is unavailable or the account exceeds 12 sentences or 720 characters per sentence, the form identifies that only wording rules and answers are in use. The complete form still has a 2,000-character limit. Use one incident per submission.

The model compares normalised sentence vectors using cosine similarity. A score below 0.43 or a gap below 0.04 between the best two groups excludes a semantic match. These are engineering choices for this small vocabulary, not measured legal confidence. A matching sentence must also contain supporting terms. Explicit patterns such as Case 13 can work independently. Negation, pronouns, omissions, mixed events, durations and descriptions of weapons can still be misunderstood.

The central BNS paths start on 1 July 2024. The two criminal statute editions are dated 6 October 2025. Historical theft comparisons and Maharashtra rent references are limited guides. There is no general historical version lookup, automatic law update, comprehensive precedent search or state-law database. Short summaries, negation, multiple actors, medical language, dates and mixed incidents can be misread. This is a limited adult-case prototype. Do not rely on it in emergencies, for children, specialist offences or as a substitute for professional review. An empty result never rules out an offence.

The local form uses CSRF-protected POST with no application storage of case summaries, no cloud submission and no response caching. Browser history, extensions and anyone able to view this PC remain privacy risks. Never enter confidential material.

Run the focused tests with the installed official library active. They use fictional prompts and copy only the required official documents into a temporary database. They verify expected software behaviour, not real-world legal accuracy.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py test assistant.test_cases --noinput
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py test assistant.test_case_semantics --noinput
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py test assistant.test_phase5 --noinput
```

The semantic regression suite checks the real cached model, selected statutes, penalty wording, source verification, missing facts and local-only behaviour. The fictional examples in `case_scenarios.py` are development checks. They have not been independently labelled by lawyers and cannot establish accuracy on real cases. A fresh installation needs the official library and cached model to reproduce them.

## Phase 6 · Finding provisions from a description

1. Open [Case Analysis](http://127.0.0.1:8000/cases/). Describe one incident in India in English. Give the incident date, each person's actions and any harm or loss. Use fictional or anonymised facts. Leave anything unknown unanswered.
2. Choose **Analyse case**. Review the event description. If asked for details, answer only what is known and choose **Update analysis**. A new description clears the previous answers. Under **Research**, some narrative questions offer **Continue in Case Analysis**.
3. **Possible provisions** are produced by specific checks on the facts and sources. The tool has 13 checked criminal punishment paths. For these it verifies the relevant BNS clause and BNSS First Schedule pages. A statutory range is conditional. It cannot predict a judgment or the sentence an individual would receive.
4. **Research matches** and **Other sections to read** suggest passages for comparison. An example to try is “An artisan was entrusted with a sculpture for restoration but converted it to his own use and sold it.” Enter 4 March 2025. Review the linked sections and the full original PDF. This example should show reading suggestions without assigning a punishment. Similar language can point to an irrelevant offence, an exception or a definition.

### What runs on the PC

The LangGraph workflow screens facts and checks potential provisions before a separate retrieval step. Eligible English accounts can search all 358 BNS section openings. Dates outside the supported period, disputed facts, multiple actors, child protection and some specialist situations can stop that search or use separate guidance. Short regional-language reports still use the limited earlier pathways. Work with one incident at a time. Check the official text, commencement, amendments, jurisdiction, defences, other applicable laws and later judgments with counsel.

The official index contains 6,751 passages from the 14 installed official documents. SQLite FTS5 ranks keyword matches with BM25. Independently, MiniLM encodes meaning and FAISS searches the official vectors. For case search, comparisons to generic events, headings and plain-language terms help rank candidates. Qwen can choose one of ten broad topics to refine an existing search. The cross-encoder compares up to 18 candidates with the report. Up to five matches can appear. Similarity and ranking thresholds are engineering choices. The models have no authority to add a punishment, fill in missing facts or change the official text.

Case Analysis keeps the summary in the current request. External model calls, tracing, case history and storing user vectors are disabled on this path. The optional AI providers on other screens remain separate. Local processing still requires a trusted device.

### Accuracy update

**Case Analysis** separates what happened from what someone intended. For an injury, include the physical act, the actual medical findings, any weapon and the context. For a taking, include who possessed the item, permission, how it moved and the stated purpose. The app can recognise more descriptions of these events and distinguish a stated goal from an actual fracture. Where the facts do not establish an element, check the follow-up question before using any suggestion.

The search prioritises closely supported section headings. Once a punishment path is verified, related reading is limited to the relevant family of provisions. Some explicit adult reports about unwanted pursuit, criminal force or requests for sexual favours can go directly to a source-linked reading suggestion. These routes provide no sentence. A missing answer, a conflicting detail or a specialist situation can still require review. Verify identity, context, ages, exceptions and legal amendments independently.

The additional offline tests can be run from the project directory.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py test assistant.test_accuracy --noinput
```

### Reproducing the local setup

- Keep the pinned sentence-transformers/all-MiniLM-L6-v2 revision from `assistant/config.py` in the local Hugging Face cache.
- The two extra offline models are Qwen/Qwen2.5-0.5B-Instruct and cross-encoder/ms-marco-MiniLM-L6-v2. Each has its own revision folder inside `trained_models/phase6`. The revision names and file digests are in `legal_ai/assistant/local_models.json`. The loader accepts the listed files only and uses safetensors without remote code. A separate test folder can be selected with `LEGAL_MODEL_HOME`.
- `legal_ai/faiss_index/official-v1.npz` stores numeric vectors. `legal_ai/assistant/official_index.json` identifies the model, release contents and matrix checksum. Active official documents are checked against the release. Uploaded files are excluded from this index. Removing a model can reduce search quality. The **Local search** line shows which components ran for returned case matches.
- On the first request the PC may take several minutes to initialise the models. Keep one server instance running for subsequent requests.
- Run the following checks from the project directory with the official library active. Only rebuild the index after verifying the PDFs and extracted text against a trusted release. Rebuilding also replaces the stored index manifest.

```powershell
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py verify_library
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py test assistant.test_phase6 --noinput
# Optional rebuild after a source review
.\.venv\Scripts\python.exe -B -X utf8 legal_ai\manage.py build_official_index
```

## Manage PDFs

1. In [Library](http://127.0.0.1:8000/library/), select **Add PDF**. Supply a title, type, author or issuer, edition, topic and jurisdiction. Confirm permission to index the document.
2. A new upload stays in review. Check the thumbnail, extracted text and edition. Scans with very little embedded text use local Windows English OCR. Review flagged pages carefully. Pages marked unreadable block activation. For such PDFs provide a complete text version or remove blank pages in an authorised replacement.
3. Select **Approve and index**. LangChain splits long passages without crossing page boundaries. Only active documents appear in search. The same bytes cannot be imported twice. A local upload never receives an official badge.
4. Open an active item to rebuild the index or archive it. Archiving removes search rows but retains the material. For an active local item, use **Upload a replacement edition**. Approval atomically swaps the editions. To reverse the change archive the newer edition and restore the previous one.
5. Limits per file are 32 MB, 1,000 pages, 60 OCR candidates, 8 million extracted characters and a 150-second parser timeout. Preprocess larger or damaged documents into smaller accessible files. Read only trusted PDFs.

## Source release

[Official source manifest](legal_ai/assistant/sources.json) records the issuing body, source URL, edition or decision date, original SHA-256 digest and expected page count. It is a fixed snapshot, without automatic legal updates. The manifest describes the Constitution, 10 central Acts and 3 Supreme Court decisions. English search and English OCR were tested. The Constitution cover includes Hindi, while the extracted body in this edition is in English. No commercial textbooks are included.

The constitutional and statutory files came from [India Code](https://indiacode.gov.in/). The three decisions came from the Supreme Court of India. The dashboard links directly to each official PDF. File checks establish consistency with the download. They do not establish current applicability, subsequent judicial treatment or that an OCR reading is correct. Verify amendments, notified commencement dates, repeals, local variations and binding precedent separately. Check the original source before citing it. Do not redistribute content without checking restrictions.

The database stores the original bytes, page text, status, revision history and searchable fragments under `legal_ai/knowledge/library.sqlite3`. Stop the server before copying the database for backup. Imported release files are stored there locally. The library is ignored by Git. Protect backups as you would the originals.

For a fresh database, download the source URLs in the manifest as CODE.pdf and run the import command with that folder. Only exact release files are accepted. Repeating an import is safe and does not unarchive a document. If a published file changes, review the new edition before updating the release. It can be added separately as a local upload in the meantime.

## Technical notes

The dashboard uses Django, PDFium in a separate process, LangChain's recursive text splitter, SQLite FTS5 with BM25 and optional Hugging Face reranking. It matches statutory headings where possible, otherwise use a text query. The splitter retains page references and corrects a few misread superscripts in the search index. Full page extraction remains unchanged. Tables, footnotes and judgments can be imperfectly segmented. Matches are excerpts, not complete provisions. A judgment may quote earlier decisions, dissenting views or arguments. Read the complete reasoning and final order.

The legacy notes use a separate FAISS cache and calibrated SVM fitted locally. The original files in data, db.sqlite3 and retired pickle indexes are excluded from PDF ingestion. The legacy Groq summary defaults to openai/gpt-oss-20b. Ask AI uses the separate provider choices above. The existing .env is private. The search endpoints use CSRF-protected POST with JSON. The library page handles PDF uploads by multipart POST. No user-supplied URLs are fetched.

## Local checks

Use the pinned project dependencies in requirements.txt with the existing CPython 3.9 environment. Windows OCR requires an English recognizer. On a fresh PC, cache the model revision from assistant/config.py in advance. The server does not download it during research. Use a supported runtime, access controls, encrypted storage and a production deployment review before any shared or hosted use.

```powershell
.\.venv\Scripts\python.exe -X utf8 legal_ai\manage.py check
.\.venv\Scripts\python.exe -X utf8 legal_ai\manage.py test assistant --noinput
.\.venv\Scripts\python.exe -X utf8 legal_ai\manage.py verify_library
```

The following command imports previously downloaded official release PDFs. Substitute the actual folder if rebuilding a library. A new checkout starts empty.

```powershell
.\.venv\Scripts\python.exe -X utf8 legal_ai\manage.py import_official ".\data\OfficialPDFs"
```

The notes-only commands are evaluate_topics, rebuild_index and check_groq. Only check_groq makes a live request. The automated tests use a temporary library for modifications and mock the external provider.
