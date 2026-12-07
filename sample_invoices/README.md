# Synthetic invoice fixtures

Regenerate using `python -m scripts.generate_samples` from the repository root. All names and transactions are fictional.

| Fixture | Intended review |
|---|---|
| CLEAN_INVOICE.pdf | Reconciles to INR 132.00 |
| MESSY_INVOICE.pdf | USD invoice with unusual line breaks and printed date formats |
| DUPLICATE_INVOICE.pdf | Different bytes with the same normalized supplier and invoice number |
| EXACT_REPEAT.pdf | Byte-for-byte clean invoice with a different filename |
| ARITHMETIC_ERROR.pdf | Prints INR 152.00 where subtotal and tax imply INR 132.00 |
| SCANNED_INVOICE.pdf | Raster-only PDF requiring OCR |
| SCANNED_INVOICE.png | Original synthetic raster image for direct image upload |
| MISSING_FIELDS.pdf | No invoice number or due date |
| AMBIGUOUS_INVOICE.pdf | Conflicting USD grand totals require inspection |
