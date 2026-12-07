import unicodedata
from difflib import SequenceMatcher

from models.invoice import number
from services.verification import parse_date

CONFIRMED = "CONFIRMED_DUPLICATE"
POTENTIAL = "POTENTIAL_DUPLICATE"
CLEAR = "NO_DUPLICATE_DETECTED"


def normalized(value):
    return "".join(char for char in unicodedata.normalize("NFKC", value or "").casefold() if char.isalnum())


def compare(left, right, left_hash, right_hash):
    vendor_a, vendor_b = (normalized(item.get("supplier")) for item in (left, right))
    invoice_a, invoice_b = (normalized(item.get("number")) for item in (left, right))
    vendor_score = SequenceMatcher(None, vendor_a, vendor_b).ratio() if vendor_a and vendor_b else 0
    invoice_score = SequenceMatcher(None, invoice_a, invoice_b).ratio() if invoice_a and invoice_b else 0
    amount_a, amount_b = (number(item.get("total")) for item in (left, right))
    date_a, date_b = (parse_date(item.get("invoice_date")) for item in (left, right))
    currency = (left.get("currency") or "").upper()
    same_amount = amount_a is not None and amount_a == amount_b and bool(currency) and currency == (right.get("currency") or "").upper()
    days = abs((date_a - date_b).days) if date_a and date_b else None
    reasons = []
    exact = bool(left_hash and left_hash == right_hash)
    identity = vendor_score == 1 and invoice_score == 1
    if exact:
        reasons.append("Identical SHA-256 document hash")
    if identity:
        reasons.append("Supplier and invoice number match after Unicode, case and punctuation normalization")
    if vendor_score >= .84 and same_amount and days is not None and days <= 14:
        reasons.append("Similar supplier, equal amount and currency, invoice dates within 14 days")
    if vendor_score >= .84 and (invoice_score == 1 or min(len(invoice_a), len(invoice_b)) >= 5 and invoice_score >= .80):
        reasons.append("Similar supplier and matching or similar invoice number")
    if vendor_score >= .92 and vendor_score < 1:
        reasons.append("High supplier-name similarity")
    classification = CONFIRMED if exact or identity else POTENTIAL if reasons else CLEAR
    return classification, {"reasons": reasons, "supplier_similarity": round(vendor_score, 3),
                            "number_similarity": round(invoice_score, 3), "days_apart": days,
                            "same_amount_and_currency": same_amount}
