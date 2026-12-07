from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Evidence(Schema):
    value: str | None = Field(default=None, max_length=2000)
    page: int | None = Field(default=None, ge=1)


class Line(Schema):
    description: Evidence = Field(default_factory=Evidence)
    quantity: Evidence = Field(default_factory=Evidence)
    unit_price: Evidence = Field(default_factory=Evidence)
    tax_rate: Evidence = Field(default_factory=Evidence)
    line_total: Evidence = Field(default_factory=Evidence)


class Invoice(Schema):
    supplier: Evidence = Field(default_factory=Evidence)
    address: Evidence = Field(default_factory=Evidence)
    tax_id: Evidence = Field(default_factory=Evidence)
    number: Evidence = Field(default_factory=Evidence)
    invoice_date: Evidence = Field(default_factory=Evidence)
    due_date: Evidence = Field(default_factory=Evidence)
    po: Evidence = Field(default_factory=Evidence)
    currency: Evidence = Field(default_factory=Evidence)
    payment_terms: Evidence = Field(default_factory=Evidence)
    subtotal: Evidence = Field(default_factory=Evidence)
    tax: Evidence = Field(default_factory=Evidence)
    total: Evidence = Field(default_factory=Evidence)
    lines: list[Line] = Field(default_factory=list, max_length=500)


FIELDS = {
    "supplier": "Supplier", "address": "Vendor address", "tax_id": "Tax ID / GSTIN",
    "number": "Invoice number", "invoice_date": "Invoice date", "due_date": "Due date",
    "po": "Purchase order", "currency": "Currency", "payment_terms": "Payment terms",
    "subtotal": "Subtotal", "tax": "Tax amount", "total": "Grand total",
}
LINE_FIELDS = {
    "description": "Description", "quantity": "Quantity", "unit_price": "Unit price",
    "tax_rate": "Tax rate (%)", "line_total": "Line total",
}


class Correction(Schema):
    fields: dict[str, str | None]
    lines: list[dict[str, str | None]] = Field(max_length=500)

    @field_validator("fields", "lines")
    @classmethod
    def validate_values(cls, value):
        rows = value if isinstance(value, list) else [value]
        expected = LINE_FIELDS if isinstance(value, list) else FIELDS
        if any(row.keys() != expected.keys() for row in rows):
            raise ValueError("Unexpected invoice fields.")
        if any(len(item or "") > 2000 for row in rows for item in row.values()):
            raise ValueError("Field values must be at most 2,000 characters.")
        return value


def number(value):
    if not value:
        return None
    import re
    raw = value.strip()
    if not re.fullmatch(r"[+-]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,14})(?:\.[0-9]{1,8})?", raw):
        return None
    try:
        result = Decimal(raw.replace(",", ""))
        return result if abs(result) < Decimal("1e14") else None
    except InvalidOperation:
        return None


class Rule(Schema):
    id: str
    level: Literal["PASS", "WARNING", "FAIL"]
    explanation: str
    actual: str | None = None
    expected: str | None = None
    timestamp: str
