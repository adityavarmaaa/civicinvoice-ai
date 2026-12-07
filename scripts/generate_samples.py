from pathlib import Path
from shutil import copyfile

import pymupdf

ROOT = Path(__file__).resolve().parents[1] / "sample_invoices"


def create(path, supplier, number, *, total="132.00", tax="12.00", po="PO-4023",
           date="2025-11-04", due="2025-12-04", messy=False, ambiguous=False, replica=False, currency="INR"):
    with pymupdf.open() as document:
        page = document.new_page()
        page.draw_rect(pymupdf.Rect(0, 0, 595, 136), fill=(.06, .14, .24), color=None)
        page.insert_text((38, 45), "SUPPLIER INVOICE", fontsize=22, color=(1, 1, 1))
        page.insert_text((38, 72), supplier, fontsize=15, color=(.7, .91, .91))
        page.insert_text((38, 106), "SYNTHETIC TRAINING DOCUMENT", fontsize=10, color=(1, 1, 1))
        address = "20 Fictional\n  Wharf Road\n        Example Borough" if messy else "20 Fictional Wharf Road, Example Borough"
        text = [
            address, "Bill to: Example Borough Council", f"Invoice number: {number}" if number else "",
            f"Invoice date: {date}", f"Due date: {due}" if due else "",
            f"Purchase order: {po}", f"Currency: {currency}", "Payment terms: Net 30", "",
            "Description                 Qty     Unit price     Tax rate     Line total",
            "Street sign brackets         2         50.00             10%         100.00",
            "Fixing kits                          1         20.00             10%           20.00",
            "", f"Subtotal: {currency} 120.00", f"Tax amount: {currency} {tax}", f"Grand total: {currency} {total}",
        ]
        if ambiguous:
            text += [f"Grand total: {currency} 172.00", "Two conflicting totals appear on the supplier copy."]
        if replica:
            text += ["Supplier reissued copy for accounts."]
        if messy:
            text = [line.replace(": ", " :          ") for line in text]
        page.insert_text((38, 170), "\n".join(text), fontsize=12, lineheight=1.55, color=(.07, .16, .27))
        document.save(path, no_new_id=True)


def main():
    ROOT.mkdir(exist_ok=True)
    create(ROOT / "CLEAN_INVOICE.pdf", "North Quay Fabrication Ltd", "NQ-2025-0042")
    create(ROOT / "MESSY_INVOICE.pdf", "Alder Paper Workshop Ltd", "APW-81", date="4 Nov / 25",
           due="December 04 2025", messy=True, currency="USD")
    create(ROOT / "DUPLICATE_INVOICE.pdf", "North Quay Fabrication Ltd", "NQ 2025 0042", replica=True)
    copyfile(ROOT / "CLEAN_INVOICE.pdf", ROOT / "EXACT_REPEAT.pdf")
    create(ROOT / "ARITHMETIC_ERROR.pdf", "Ember Signworks Ltd", "ES-231", total="152.00")
    create(ROOT / "MISSING_FIELDS.pdf", "Brook Meter Service Ltd", "", due="")
    create(ROOT / "AMBIGUOUS_INVOICE.pdf", "Sable Paving Ltd", "SP-055", ambiguous=True, currency="USD")
    with pymupdf.open() as digital:
        source = ROOT / "CLEAN_INVOICE.pdf"
        with pymupdf.open(source) as template:
            digital.insert_pdf(template)
        page = digital[0]
        page.add_redact_annot(pymupdf.Rect(33, 56, 540, 80), fill=(.06, .14, .24))
        page.add_redact_annot(pymupdf.Rect(33, 196, 540, 235), fill=(1, 1, 1))
        page.apply_redactions()
        page.insert_text((38, 72), "Birch Relay Company Ltd", fontsize=15, color=(.7, .91, .91))
        page.insert_text((38, 215), "Invoice number: BRC-2025-071", fontsize=12)
        page.insert_text((38, 234), "Invoice date: 2025-11-04", fontsize=12)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2.4, 2.4), alpha=False)
        pix.save(ROOT / "SCANNED_INVOICE.png")
        with pymupdf.open() as scanned:
            target = scanned.new_page()
            target.insert_image(target.rect, stream=pix.tobytes("png"))
            scanned.save(ROOT / "SCANNED_INVOICE.pdf", no_new_id=True, deflate=True)
    print(f"Generated synthetic fixtures in {ROOT}")


if __name__ == "__main__":
    main()
