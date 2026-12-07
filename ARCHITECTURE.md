# Architecture

```mermaid
flowchart TD
  U[Clerk] --> S[Streamlit workspace]
  S --> W[Workflow and review policy]
  W --> F[Validated content-addressed source files]
  W --> D[PyMuPDF and Pillow]
  D -->|Pages needing OCR| T[Tesseract]
  D -->|Numbered page text| A[Ollama structured extraction]
  T --> A
  A -->|Original evidence or manual-entry state| W
  W --> V[Decimal financial verification]
  W --> M[Duplicate comparison]
  V --> Q[(SQLite)]
  M --> Q
  W --> Q
```

- **UI** renders the dashboard, document source and evidence, review actions, register, duplicate history, audit and health. It reads business outcomes from the workflow and database.
- **Document service** checks extensions, signatures or decoders and size, image pixels and PDF page limits. It reads each PDF page, rendering low-text pages for OCR. It records method, page number, elapsed time, OCR errors, empty pages and genuine Tesseract word confidence when available. Native rendering timeouts are best-effort and checked between pages.
- **AI service** sends numbered text to a loopback-only Ollama endpoint with the Pydantic JSON schema and untrusted-document instructions. It handles absent, empty, malformed or out-of-schema responses and stores empty fields for manual entry when AI fails. Source page citations are validated against available page numbers, and reviewers verify the actual evidence. Field confidence is unavailable from the model.
- **Financial service** applies date, amount, line, tax, policy and document-quality rules independently of Ollama. It preserves result history with actual values, expected values and UTC timestamps.
- **Duplicate service** compares SHA-256, normalized identity, supplier similarity, invoice number similarity and same-currency amounts near the invoice date. Only identical hashes or exact normalized identity establish a confirmed signal. Changed comparison inputs create a new match fingerprint.
- **Workflow** inserts RECEIVED and moves to PROCESSING, persists extraction and checks, then enters NEEDS_REVIEW. Approval, rejection and duplicate confirmation create terminal states. Approval rechecks current data, matches and financial rules within a serialized write transaction. It requires explicit human attestation. A reasoned reviewer action can recover interrupted processing into manual review.

## Storage and relationships

The version-1 schema initializes automatically. SQLite uses foreign keys, WAL and bounded connection waits. The unique hash keeps one source and one invoice record per exact document. An invoice has line items, validation snapshots, audit events and review comments. A duplicate match references both invoice rows and may have one decision. Comparison snapshots persist with the match. Application settings provide a schema table for future persisted policy. Current policy comes from environment variables.

Source bytes reside in the configured local filesystem. A temporary file is renamed atomically into the source store and removed if temporary writing fails. The filesystem and SQLite are distinct resources. A crash between writing the source file and committing SQLite can leave an orphaned file. Interrupted jobs can be recovered to manual review from the review page. Infrastructure failure prevents an approval transaction from committing.
