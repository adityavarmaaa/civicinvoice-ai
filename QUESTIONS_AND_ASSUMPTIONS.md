# Questions & Assumptions

No council interviews took place. The answers below are prototype defaults. Confirm all policies and operating limits with the council before production. Approval is especially important for mandatory fields, dates, currencies, purchase orders, tax treatment, duplicate decisions, permissions, retention, hosting and the audit trail.

| Question | Why it matters | Information required from the council | Prototype assumption | Impact if wrong |
|---|---|---|---|---|
| What formats are accepted? | Determines ingestion coverage | Accepted file types and representative examples | PDF, PNG, JPEG | Additional conversion or intake rules |
| How many invoices arrive per week? | Determines throughput | Normal and peak counts and reviewer concurrency | Low-concurrency pilot | Queues and database changes |
| What maximum document sizes and page counts are needed? | Bounds memory and processing time | Typical files and largest approved examples | 15 MB, 25 pages, 90-second document budget | Rejected uploads or longer processing |
| Are supplier master records available? | Establishes canonical identities | System, identifiers and access terms | Names come from documents and review | False duplicate signals or missed matches |
| Which invoice fields are mandatory? | Sets approval gates | Mandatory fields by document type | Supplier, number, invoice date, currency and total | Policy could block valid documents or admit incomplete ones |
| What PO rules apply? | Prevents invalid purchasing approvals | Supplier groups, thresholds and exceptions | Missing PO warns by default, optional mandatory setting | Excessive intervention or skipped business controls |
| Which currencies are supported? | Determines arithmetic and reporting | Valid currency list and FX conventions | INR and USD codes, with separate totals and no conversion | Incorrect interpretation or unsupported currencies |
| Which tax systems apply? | Affects validation | Jurisdictions, rounding rules, exemptions and reverse charge | Numeric additive tax, optional GSTIN format | Specialized invoices need additional rules |
| What is the duplicate payment policy? | Sets hold and release criteria | Canonical ID, historical lookback and escalation | Exact hash blocked; exact normalized identity held; similar pairs investigated | False holds or duplicate payment exposure |
| Who can approve or override? | Determines accountability | Roles, segregation of duties and limits | Self-reported prototype reviewer; warnings block unless override enabled | Unacceptable access and separation of duties |
| How long are records retained? | Affects storage, legal holds and deletion | Retention by record type and legal hold workflow | Retained until operator-approved development reset | Overretention or premature deletion |
| What data protection rules apply? | Sets privacy boundaries | Data categories, legal basis, residency and encryption requirements | Local loopback AI, restricted filesystem ownership | Additional controls and DPIA may be required |
| Is local hosting mandatory? | Changes deployment and connectivity | Network restrictions and hosting approval | Local for operational data; public mode uses synthetic samples | Infrastructure may need redesign |
| What audit controls apply? | Defines chain of custody | Required history, immutability, export and monitoring | SQLite audit with self-reported names and UTC timestamps | Independent append-only storage may be required |
| Which accessibility standards apply? | Determines acceptance criteria | Target WCAG level and assistive technology support | High-contrast theme, keyboard-accessible Streamlit controls | Formal accessibility remediation |
| Which payment system is used? | Determines eventual integration | Vendor, workflow, identifiers and sandbox access | Standalone review record with no payment integration | Integration and reconciliation design changes |
| Which invoice languages occur? | Affects OCR accuracy | Language mix and representative samples | English OCR by default, configurable language data | Document routing or new language packs |
| What extraction error rate is acceptable? | Defines benchmark and review effort | Targets by field and representative labelled corpus | No production accuracy claim; mandatory source comparison | Model changes and systematic evaluation |
| What is the human review workflow? | Defines ownership and decisions | Queues, service levels, second review and exception policy | One explicit review decision, reasoned exceptions | Multi-stage state machine and authorization |

Other prototype assumptions include ISO dates for verification, English-style decimal notation, positive invoices only, line totals before tax, line rates in percentage points, no currency conversion, an additive tax model and a default absolute rounding tolerance of 0.02. Duplicate comparison covers active records, using the earlier pending record as canonical unless a matching record is already approved. Exact repeats use the existing record and create an audit event. The current thresholds use an approximate string similarity score and a 14-day window.
