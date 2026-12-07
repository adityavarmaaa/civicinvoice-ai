# CivicInvoice AI: Aditya Varma

## The problem, in my words

Council clerks retype invoice details from digital PDFs and scans. A typing error can change an amount or date, and a resubmission can get paid twice. CivicInvoice AI creates a review record with the source page, extracted or manually entered values, financial checks and reasons for suspected duplicates. An explicit human decision is recorded in an audit trail. The prototype has no connection to a payment system.

## Questions I asked (and the answers), and questions I'd still ask

No council representative was interviewed. The [questions and assumptions register](QUESTIONS_AND_ASSUMPTIONS.md) documents the information needed and why each answer matters.

- **Questions before production** include expected invoice volume, accepted formats and languages, source systems, review stages and measured extraction accuracy.
- **Answers still needed** include real document samples, supplier master records, PO matching rules, invoice types, currency and tax policy.
- **Council decisions required** include mandatory data, duplicate treatment, reviewer permissions and delegated overrides, hosting, retention, data protection, audit and accessibility standards.

## Assumptions I made

The pilot assumes PDF/PNG/JPEG, up to 15 MB and 25 pages by default, English OCR, a single low-concurrency workspace, one human review decision and locally stored files. The prototype accepts positive invoices, additive tax, pre-tax line totals, decimal amounts with a dot separator and ISO review dates. The prototype supports INR and USD and reports their amounts separately. Supplier, invoice number, invoice date, currency and total are mandatory. Purchase order and due date policies are configurable, and GSTIN format checking is opt-in. Warnings require explicit acknowledgement by default. Set `WARNINGS_REQUIRE_OVERRIDE=true` to block warnings until resolved or overridden. Set `ALLOW_WARNING_OVERRIDE=true` to allow approval with warnings when the reviewer supplies a reason. The earlier active record is the canonical pending invoice, with an already-approved match taking precedence. The [full assumption register](QUESTIONS_AND_ASSUMPTIONS.md) covers operational consequences.

## What I built and how to run it

The Streamlit/Pandas/Plotly frontend provides an operational dashboard, document upload, two-column source and review screen, searchable register with CSV, duplicate investigation, audit, assumptions and system health. PyMuPDF and Pillow parse or render documents, Tesseract adds OCR, and Ollama extracts Pydantic-validated evidence on loopback. Python Decimal rules and SQL transactions control approval. SQLite holds the audit and metadata and the source files remain on the local filesystem. See [Architecture](ARCHITECTURE.md) and [Privacy and Security](PRIVACY_AND_SECURITY.md). The repository code is MIT-licensed. Dependencies retain their own licenses, including the AGPL or commercial licensing terms for PyMuPDF.

**Windows prerequisites.** Install Git and Python 3.12 or later. Tesseract is required for image and scan OCR. An installer linked from the [Tesseract installation documentation](https://tesseract-ocr.github.io/tessdoc/Installation.html) is available for Windows. Include English language data. Install [Ollama for Windows](https://ollama.com/download/windows) if you want AI extraction. Digital PDF text, validation and manual review work without Ollama.

```powershell
git clone https://github.com/adityavarmaaa/civicinvoice-ai.git
Set-Location civicinvoice-ai
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

If Tesseract is absent from PATH, edit `.env` to point to the executable. For the default Windows installation, the setting is `TESSERACT_CMD="C:/Program Files/Tesseract-OCR/tesseract.exe"`. Check the binary before running scan tests.

```powershell
& 'C:/Program Files/Tesseract-OCR/tesseract.exe' --version
ollama pull qwen2.5:3b
ollama list
.\.venv\Scripts\python.exe -m scripts.generate_samples
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open the localhost address printed by Streamlit, typically `http://127.0.0.1:8501`. The first launch creates the SQLite schema and document directory in `runtime/`. Synthetic samples are bundled and are only ingested after selecting one and pressing **Process invoice**. For test data reset, stop Streamlit and explicitly run `.\.venv\Scripts\python.exe -m scripts.reset_demo --confirm`. This deletes the app’s local database and source documents.

**Troubleshooting.** Use System Health to check the configured model and OCR binary. Start Ollama Desktop or run `ollama serve` if the service is absent. If the model is missing, pull the configured model. If inference fails, the review page offers manual entry and shows the reason. Adjust `OLLAMA_TIMEOUT` for slower machines. If scan text is empty, check `TESSERACT_CMD`, OCR language data and source readability. The review screen shows errors by page. If dates or amounts are printed in other formats, correct saved values to ISO dates and decimals after inspecting the source. Keep the runtime directory writable and outside any versioned paths.

**Streamlit Community Cloud.** After pushing your reviewed branch to GitHub, create an app from that repository, branch `main`, entry point `app.py` and Python 3.12. Set `PUBLIC_DEMO = "true"` in the app’s Advanced settings Secrets to set the root-level environment variable. Confirm that only bundled synthetic samples are available on Upload and that System Health shows Ollama disabled. The app works with manual review. A hosted demo cannot use the Ollama service on your Windows machine. The bundled `packages.txt` requests Tesseract and English OCR data on Community Cloud. Hosted runtime storage is disposable and shared, so use fictional data only.

## How I checked it works

See the executed commands, results, skipped cases and browser verification in [Verification Log](VERIFICATION_LOG.md). Automated checks cover digital and scanned extraction, AI response contracts and failure states, financial arithmetic, duplicates, concurrency, transactions and human review. GitHub Actions compiles the application and runs tests with no requirement for Ollama or Tesseract.

## How I used AI tools

Codex helped implement and test the code, generate synthetic fixtures and draft documentation. Ollama can extract structured invoice facts locally. I require clerks to verify source documents before an approval. The project owner remains responsible for reviewing generated code, tests, documentation and deployment settings before publishing or operating it.

## What I'd do next with more time

Integrate supplier master data and purchase-order matching. Add authenticated roles, segregation of duties and finance-specific approval limits. Design a council-approved payment system integration with reconciliation and independent audit. Establish hardened deployment, data retention and encryption, monitoring and alerting, formal accessibility checks and a larger multilingual accuracy and load benchmark.

## Demo: [(https://www.loom.com/share/cdffe714d42f42fab5308bce56cb6801)]

The captioned recording shows actual Chromium runs with synthetic PDF and scan uploads, duplicate prevention, arithmetic checks, approval and the audit trail. The walkthrough uses manual entry. The [verification log](VERIFICATION_LOG.md) records the live Ollama timeouts and the incorrect invoice number returned by the smaller model.
