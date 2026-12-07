# Demo Script

**Length** 3–5 minutes. Use a fresh demo workspace and the bundled fictional invoices. The script works with manual entry if Ollama is unavailable. Prepare the app and the synthetic sample dropdown before recording.

| Time | On screen | Narration and actions |
|---|---|---|
| 0:00–0:25 | Overview | Open CivicInvoice AI. Point out pending and approved counts, the status chart and recent audit events. Explain the prototype records review decisions and has no payment connection. |
| 0:25–1:25 | Upload and review | Select **Upload Invoice → CLEAN_INVOICE.pdf → Process invoice → Open invoice review**. Show the preview, text, page citation and extraction source. Verify North Quay Fabrication Ltd, NQ-2025-0042, 2025-11-04, due 2025-12-04, PO-4023, INR, 120 subtotal, 12 tax and 132 total. For manual entry, add Street sign brackets (2 × 50, 10%, 100) and Fixing kits (1 × 20, 10%, 20) using the editor’s blank add row. Select **Save corrections**. Show the pass results. |
| 1:25–2:15 | Duplicate detection | Upload **EXACT_REPEAT.pdf**. Show the prevented repeat and exact hash row. Then upload **DUPLICATE_INVOICE.pdf**. If working manually, enter the same supplier and printed number NQ 2025 0042 and save. Open **Duplicate review**, compare the matching supplier and number, enter “Same printed identity on a reissued copy,” and select **Save duplicate decision**. |
| 2:15–3:20 | Validation failure | Upload **ARITHMETIC_ERROR.pdf**. Enter or verify the fictional supplier Ember Signworks Ltd, ES-231, the same dates, PO, currency, line items and tax as the clean fixture, and the printed total of 152.00. Save and show `amount.reconcile` and disabled approval. The source actually contains a discrepancy. Record rejection or leave it pending supplier clarification. |
| 3:20–4:10 | Human approval | Return to the clean invoice. For a visible correction, fill the payment terms with **Net 30** when blank. If already extracted, demonstrate fixing a draft entry before saving. Select **Rerun validation**, then check the saved-value attestation and select **Approve saved invoice**. |
| 4:10–4:40 | Audit trail | Show the exact repeat, duplicate decision, correction, validation and approval events. End on the Overview with the updated counts. |

Recording checklist

- Use synthetic fixtures and a clean runtime directory.
- Include the source preview, manual or AI source label, arithmetic blocker and duplicate reasons.
- Show the human attestation and resulting audit entry. Blur any unrelated desktop information.
- Record a 3–5 minute video and add its real link to the README.
