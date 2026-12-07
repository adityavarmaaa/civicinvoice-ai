# Privacy and Security

CivicInvoice AI is a single-workspace prototype. Use only synthetic invoices in any public demonstration. A review decision is recorded locally and has no payment-system effect.

| Threat | Prototype control and limitation |
|---|---|
| Unsafe or misleading upload | Restrict extensions, check signatures and decoders, cap bytes, pages and pixels, store with hash names, and render page images. Keep document libraries current. Native parsers need an isolated worker for hostile workloads. |
| Prompt injection or fabricated extraction | Delimit input as untrusted JSON, request structured facts only, validate response shape and page references, and require source comparison. Prompt instructions cannot guarantee extraction accuracy. |
| Database and spreadsheet injection | Bind SQL parameters, constrain relationships and escape formula-like strings in CSV exports. |
| Network disclosure | AI accepts HTTP loopback endpoints only, does not follow redirects and bypasses proxy environment settings. Only extracted text is sent to the local model. OCR runs locally. |
| Concurrency and replay | Use serialized write transactions, unique document hashes, review revisions and approval-time duplicate checks. |
| Unauthorized access or modification | Local operator controls access to the host and data, and uses localhost when running privately. Reviewer identity is self-reported. SQLite and stored files are writable by the application account. |

## Data lifecycle

SQLite retains structured evidence, current corrections, document page text, OCR diagnostics, validation snapshots, duplicate reasons and decisions, comments and audit metadata. Source binaries live in the configured document directory to support later review. Temporary upload copies are deleted after atomic rename or failure. Tesseract also uses temporary files for processing. The development reset is explicit and deletes only the application database and its dedicated documents directory. Confirm retention, backups and deletion rules before operational use.

An invoice can include bank details in source pixels or page text. The extraction prompt excludes bank fields from structured records. The text view masks matching bank-labelled lines as a convenience, with no guarantee of complete redaction. Treat source previews, page text and runtime storage as sensitive. Untrusted values shown in captions are escaped to prevent Markdown from embedding remote images. Do not put banking or personal data in comments. Normal audit events omit full invoice text and financial details. Avoid enabling verbose third-party logging.

Store configuration in environment variables or a local ignored `.env`. Keep actual documents, the runtime directory, SQLite sidecar files and secrets out of source control. Use restrictive OS permissions and encryption for data at rest as required.

## Public deployment

Set `PUBLIC_DEMO=true` to remove arbitrary upload and disable Ollama. The demo exposes bundled fictional documents and a shared SQLite workspace. Reviewer names and comments are visible to other demo users. Hosted storage may reset and should be treated as disposable. Use approved infrastructure, authentication, role-based permission checks, isolation, managed secrets, retention policies and an independent audit store before accepting confidential invoices.
