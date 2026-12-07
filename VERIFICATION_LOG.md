# Verification Log

Verification used synthetic data only, on Linux with Python 3.12.14, Chromium and Tesseract 5.5.0. Ollama 0.6.8 served the default qwen2.5:3b model in a CPU container. The Windows commands are documented, with the equivalent setup executed on Linux.

| ID | Invoice fixture | Expected | Observed | Outcome | Verification |
|---|---|---|---|---|---|
| DOC-01 | CLEAN_INVOICE, combined twice | Readable PDF text with both page references | Both pages returned in order with the printed invoice number | Pass | PyMuPDF integration test |
| DOC-02 | SCANNED_INVOICE.pdf and SCANNED_INVOICE.png | Raster OCR on each input | Tesseract returned Birch Relay Company and BRC-2025-071 with its word confidence | Pass | Real OCR integration tests and PNG evidence in Chromium |
| DOC-03 | Synthetic invalid, empty, oversized and renamed content | Reject mismatched or invalid inputs | Cases rejected. Invalid PDF error rendered in browser | Pass | Parameterized tests and Playwright |
| DOC-04 | SCANNED_INVOICE.png | Missing OCR surfaces a usable error | Page marked failed and empty with installation guidance | Pass | Missing-binary test |
| AI-01 | Synthetic Ollama response | Validate shape, missing fields, dates and citations | Valid partial result parsed. Malformed, empty, wrong type and unexpected fields rejected. An invalid citation was cleared and invalid date remained visible for verification | Pass | AI and financial unit tests |
| AI-02 | CLEAN_INVOICE.pdf | Ollama unavailable leaves fields empty and source usable | Manual entry, digital source image and numbered text displayed. Timeout, missing model and unreachable errors exercised independently | Pass | Browser, workflow and HTTP error tests |
| AI-03 | CLEAN_INVOICE.pdf, pre-currency-change fixture | Complete live inference within 180 s | Loopback Ollama and model were present. Initial high-context request timed out at 180 s | Fail on initial attempt | Live pytest. Reduced the context for short documents and bounded output by input length |
| AI-04 | CLEAN_INVOICE.pdf (INR) | Complete live qwen2.5:3b inference | Reduced-context run still timed out at 300 s. A fresh-server retry with a simplified generation schema timed out at 180 s. An exploratory 0.5b run was interrupted during the server restart | Live inference unverified | Actual loopback requests reached Ollama 0.6.8 and the runner loaded the model. The application returned its timeout or connection error instead of populating fields |
| FIN-01 | CLEAN_INVOICE and ARITHMETIC_ERROR | Reconcile INR 132.00 and block INR 152.00 | All checks pass on the reconciled record. Arithmetic-failure record displays a critical error and an inactive approval button | Pass | Decimal unit tests and Playwright |
| FIN-02 | Synthetic field variations, MISSING_FIELDS pattern | Find missing or invalid fields, invalid dates, negative amounts, and unsupported currencies | Critical rules triggered. INR/USD remained supported as distinct currencies. Rounding boundary tested at 0.02 and 0.01 | Pass | Parameterized financial tests |
| DUPE-01 | CLEAN_INVOICE and EXACT_REPEAT | Keep one canonical record after an identical upload | Four concurrent attempts created one invoice and three audited repeats. Browser showed the exact repeat warning | Pass | Concurrent workflow test and Playwright |
| DUPE-02 | CLEAN_INVOICE and DUPLICATE_INVOICE | Hold normalized identity match and allow confirmation | Different file hashes, matching normalized identity, comparison and confirmation shown. Approval blocked for the second record | Pass | Workflow and Playwright |
| DUPE-03 | Fictional fuzzy name and similar invoice number | Potential-only signal with a review decision and history | Fuzzy match remained potential. A change to comparison values produced a new decision requirement. Unrelated comparison returned clear | Pass | Duplicate and workflow tests |
| REVIEW-01 | CLEAN_INVOICE | Save manual line edits and require attestation | Two edits persisted. Browser recorded human approval after attestation, and the approved count updated | Pass | Playwright and transaction tests |
| REVIEW-02 | ARITHMETIC_ERROR and SCANNED_INVOICE.png | Record comments and a rejection, enforce warning policy | Comment and rejection persisted. Warning acknowledgement and reasoned override checks passed | Pass | Playwright and workflow tests |
| DB-01 | Disposable SQLite workspace | Initialize, persist and constrain the database | Fresh version-1 database, audit persistence, foreign-key enforcement, rollback and parameterized strings verified | Pass | SQLite integration tests |
| UI-01 | Empty workspace and populated synthetic workspace | All eight views render, register exports filtered data, chart and metrics update | Navigation, empty states, exact matching, source preview, CSV download, chart and populated counts exercised. Narrow 390 px viewport displayed a single-column layout without horizontal page overflow | Pass | AppTest, Playwright, and desktop/mobile screenshot inspection |
| UI-02 | Synthetic demo workspace | Public mode accepts samples only and disables AI access | No upload widget, health reported disabled AI, and service rejected arbitrary uploads | Pass | AppTest and workflow test |

## Defects and corrections

- Warning policy originally blocked missing PO even under the optional PO policy. Added explicit acknowledgement by default plus configurable reasoned override or warning blocking.
- The PNG and PDF scan samples originally shared the same dropdown label. The selector now uses filename and extension.
- At a narrow viewport, the app header obscured the top of the overview banner. Adjusted vertical spacing and inspected the revised layout.
- The browser script initially clicked while the upload widget was rerunning. Waiting for the upload to settle made the browser scenario repeatable. Clipboard selections and checkbox input needed Playwright to interact with the visible grid and checkbox labels.
- The first scanned PDF generator stored an uncompressed pixmap. PNG embedding and PDF deflation reduced the generated PDF from about 8.3 MB to about 97 KB.
- After the first live timeout, short invoices were changed to request smaller context windows and bounded output. A later change kept the Ollama grammar focused on structure and moved size checks to Pydantic parsing to avoid expensive generation constraints.

## Executed suite results

- A fresh Linux Git clone installed all pinned requirements with no broken dependencies. The fixture generator reproduced the committed files byte for byte. Compilation succeeded. Chromium opened the app from the checkout and initialized its SQLite runtime.
- `python -m pytest -q` returned **59 passed, 1 skipped**. It ran Tesseract against both scan fixtures. The optional model test was skipped in this invocation.
- `SKIP_REAL_OCR=1 python -m pytest -q` returned **57 passed, 3 skipped**. The intentional skips were both scan integration cases and live Ollama.
- The dedicated live suite with the 300-second timeout returned **56 passed, 1 failed** on the prior revision. The final 180-second focused live retry returned **1 failed**, also from a timeout. The application retains the manual review workflow and the ordinary test suite exercises its response contract and error handling.
- The browser checks covered all eight pages, field and line edits, approval, rejection, duplicate investigation, the arithmetic blocker numerically sorted decimal CSV export and distinct INR and USD dashboard totals.

## Commands

```bash
python -m scripts.generate_samples
python -m compileall -q app.py components config database models services scripts tests
python -m pip check
python -m pytest -q
SKIP_REAL_OCR=1 python -m pytest -q
RUN_LIVE_OLLAMA=1 LIVE_OLLAMA_TIMEOUT=300 python -m pytest -q --tb=short
RUN_LIVE_OLLAMA=1 LIVE_OLLAMA_TIMEOUT=180 python -m pytest -q --tb=short tests/test_ai.py::test_live_model
```

The ordinary suite intentionally skips the live model unless enabled. CI also skips the two external Tesseract OCR cases. Community Cloud deployment and Windows native execution were outside this Linux verification environment.
