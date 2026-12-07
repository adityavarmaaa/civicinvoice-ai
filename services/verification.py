import re
from datetime import date, datetime, timezone
from decimal import Decimal

from models.invoice import Rule, number


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_date(value):
    if value and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


def verify(fields, lines, document, cfg, today=None):
    results = []
    timestamp = now()
    today = today or date.today()

    def check(rule_id, ok, explanation, actual=None, expected=None, severity="FAIL"):
        results.append(Rule(id=rule_id, level="PASS" if ok else severity, explanation=explanation,
                            actual=None if actual is None else str(actual),
                            expected=None if expected is None else str(expected), timestamp=timestamp))

    def reconcile(rule_id, actual, expected, explanation):
        check(rule_id, abs(actual - expected) <= cfg.tolerance, explanation, actual, expected)

    for key in ("supplier", "number", "invoice_date", "currency", "total"):
        check(f"required.{key}", bool(fields.get(key)), f"{key.replace('_', ' ').capitalize()} is required.",
              fields.get(key), "Present")
    currency = fields.get("currency")
    if currency:
        check("currency.supported", currency in ("INR", "USD"), "Use a supported currency code.", currency, "INR or USD")
    invoice = parse_date(fields.get("invoice_date"))
    due = parse_date(fields.get("due_date"))
    for key, parsed in (("invoice_date", invoice), ("due_date", due)):
        if fields.get(key):
            check(f"date.{key}", parsed is not None, "Enter a valid date in YYYY-MM-DD format.", fields[key])
    if invoice:
        check("date.future", invoice <= today, "Invoice date must be today or earlier.", invoice, today)
    check("date.due_required", bool(fields.get("due_date")) or not cfg.require_due, "Due date policy.", fields.get("due_date"))
    if due and invoice:
        check("date.order", due >= invoice, "Due date must be on or after invoice date.", due, invoice)
    check("po.present", bool(fields.get("po")), "Purchase order is missing when no PO is entered.", fields.get("po"),
          severity="FAIL" if cfg.require_po else "WARNING")
    if cfg.gstin and fields.get("tax_id"):
        check("tax.gstin", bool(re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]", fields["tax_id"])),
              "GSTIN format check.", fields["tax_id"], severity="WARNING")

    amounts = {key: number(fields.get(key)) for key in ("subtotal", "tax", "total")}
    for key, value in amounts.items():
        if fields.get(key):
            check(f"amount.{key}", value is not None and value >= 0, "Use a nonnegative decimal amount.", fields[key])
        elif key != "total":
            check(f"amount.{key}", False, f"{key.capitalize()} is missing. Enter zero when explicitly verified.",
                  severity="WARNING")
    subtotal, tax, total = amounts.values()
    if total is not None:
        check("amount.unusual", total <= cfg.unusual_amount, "Grand total is compared with the configured review threshold.",
              total, cfg.unusual_amount, severity="WARNING")
    if all(value is not None for value in (subtotal, tax, total)):
        reconcile("amount.reconcile", total, subtotal + tax, "Grand total must equal subtotal plus tax.")
    check("lines.present", bool(lines), "Review line items against the original document.", severity="WARNING")
    recorded_totals = []
    computed_tax = []
    for index, line in enumerate(lines, 1):
        prefix = f"line.{index}"
        qty = number(line.get("quantity"))
        unit = number(line.get("unit_price"))
        rate_text = (line.get("tax_rate") or "").strip()
        if rate_text.endswith("%"):
            rate_text = rate_text[:-1].strip()
        rate = number(rate_text)
        value = number(line.get("line_total"))
        check(f"{prefix}.description", bool(line.get("description")), "Line description is missing.", severity="WARNING")
        for key, amount in (("quantity", qty), ("unit_price", unit), ("line_total", value), ("tax_rate", rate)):
            if key != "tax_rate" or line.get(key):
                check(f"{prefix}.{key}", amount is not None and amount >= 0 and (key != "tax_rate" or amount <= 100),
                      "Enter a nonnegative number. Tax rates range from 0 to 100 percent.", line.get(key))
        if qty is not None and unit is not None and value is not None:
            reconcile(f"{prefix}.arithmetic", value, qty * unit, "Line total must equal quantity times unit price.")
        if value is not None:
            recorded_totals.append(value)
            if rate is not None:
                computed_tax.append(value * rate / Decimal(100))
    if lines and len(recorded_totals) == len(lines) and subtotal is not None:
        reconcile("lines.subtotal", subtotal, sum(recorded_totals), "Subtotal must equal the sum of line totals.")
    if lines and len(computed_tax) == len(lines) and tax is not None:
        reconcile("lines.tax", tax, sum(computed_tax), "Tax must equal the sum of calculated line taxes.")
    elif lines and tax is not None:
        check("lines.tax", False, "Tax could not be reconciled because line rates or totals are missing.", severity="WARNING")
    issues = [p["number"] for p in document.get("pages", [])
              if p["error"] or not p["text"] or (p["method"] == "OCR" and
                 (p["confidence"] is None or p["confidence"] < 75))]
    check("document.quality", not issues, "Check unreadable or low OCR-confidence pages against the original.",
          ", ".join(map(str, issues)) or None, severity="WARNING")
    return results
