from dataclasses import replace
from decimal import Decimal

import pytest

from services.duplicates import CLEAR, CONFIRMED, POTENTIAL, compare
from services.verification import verify


def result(cfg, clean):
    return {rule.id: rule.level for rule in verify(*clean, {}, cfg)}


def test_clean_totals(cfg, clean):
    assert set(result(cfg, clean).values()) == {"PASS"}


@pytest.mark.parametrize(("field", "value", "rule"), [
    ("total", "152.00", "amount.reconcile"),
    ("tax", "15.00", "lines.tax"),
    ("subtotal", "118.00", "lines.subtotal"),
    ("total", "-132.00", "amount.total"),
    ("total", "NaN", "amount.total"),
    ("currency", None, "required.currency"),
    ("currency", "EUR", "currency.supported"),
    ("supplier", None, "required.supplier"),
    ("number", None, "required.number"),
    ("invoice_date", "2025-02-31", "date.invoice_date"),
    ("invoice_date", "2099-01-01", "date.future"),
    ("due_date", "2025-10-01", "date.order"),
])
def test_financial_failures(cfg, clean, field, value, rule):
    clean[0][field] = value
    assert result(cfg, clean)[rule] == "FAIL"


def test_rounding_and_line_amount(cfg, clean):
    clean[0]["total"] = "132.02"
    assert result(cfg, clean)["amount.reconcile"] == "PASS"
    assert result(replace(cfg, tolerance=Decimal("0.01")), clean)["amount.reconcile"] == "FAIL"
    clean[1][0]["line_total"] = "90"
    assert result(cfg, clean)["line.1.arithmetic"] == "FAIL"


def test_policy(cfg, clean):
    clean[0].update(po=None, due_date=None, tax_id="invalid")
    rules = result(replace(cfg, require_po=True, require_due=True, gstin=True), clean)
    assert rules["po.present"] == rules["date.due_required"] == "FAIL"
    assert rules["tax.gstin"] == "WARNING"


def test_duplicate_identity_and_hash(clean):
    fields, _ = clean
    other = dict(fields, number="nq 2025 0042", supplier="North Quay Fabrication, LTD")
    assert compare(fields, other, "a", "b")[0] == CONFIRMED
    assert compare({}, {}, "x", "x")[0] == CONFIRMED


def test_potential_and_unrelated(clean):
    fields, _ = clean
    other = dict(fields, number="NQ-2025-0043", supplier="North Quay Fabrications Ltd")
    result, details = compare(fields, other, "a", "b")
    assert result == POTENTIAL and details["same_amount_and_currency"]
    assert compare(fields, dict(other, supplier="Delta Services SA"), "a", "b")[0] == CLEAR


def test_usd_is_supported_and_equal_other_currency_is_not_amount_match(cfg, clean):
    fields, lines = clean
    usd = dict(fields, currency="USD")
    assert result(cfg, (usd, lines))["currency.supported"] == "PASS"
    _, details = compare(fields, usd, "a", "b")
    assert details["same_amount_and_currency"] is False
