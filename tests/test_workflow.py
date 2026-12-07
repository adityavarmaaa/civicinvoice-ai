from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import sqlite3
import json

import pytest

from conftest import SAMPLES
from database.store import Store, audit
from services.workflow import ReviewError, Workflow


def submit(flow, name="CLEAN_INVOICE.pdf"):
    return flow.sample(SAMPLES / name)[0]


def save(flow, invoice, clean):
    flow.correct(invoice, flow.detail(invoice)["revision"], *clean, "Test clerk")
    return flow.detail(invoice)["revision"]


def test_persistence_corrections_approval_and_comment(flow, clean):
    invoice = submit(flow)
    initial = flow.detail(invoice)
    assert initial["source"] == "Manual entry" and all(value is None for value in initial["fields"].values())
    revision = save(flow, invoice, clean)
    flow.approve(invoice, revision, "Test clerk", True, False)
    flow.comment(invoice, "Test clerk", "Verified against the fictional source.")
    reopened = Store(flow.store.storage)
    reopened.initialize()
    item = Workflow(reopened, flow.cfg).detail(invoice)
    assert item["status"] == "APPROVED" and item["lines"] == clean[1]
    assert item["evidence"]["number"]["value"] is None
    assert {"Upload", "Extraction failure", "Validation", "Duplicate detection", "Field correction", "Approval", "Comment"} <= {
        row["event"] for row in reopened.rows("SELECT event FROM audit_events")
    }
    assert len(reopened.rows("SELECT 1 FROM validation_results")) >= 3
    assert reopened.rows("SELECT reviewer FROM review_comments")[0]["reviewer"] == "Test clerk"


def test_critical_approval_block_and_reject(flow, clean):
    invoice = submit(flow, "ARITHMETIC_ERROR.pdf")
    with pytest.raises(ReviewError, match="critical"):
        flow.approve(invoice, 0, "Test clerk", True, False)
    clean[0]["total"] = "152.00"
    revision = save(flow, invoice, clean)
    with pytest.raises(ReviewError, match="critical"):
        flow.approve(invoice, revision, "Test clerk", True, True)
    with pytest.raises(ReviewError, match="reason"):
        flow.reject(invoice, revision, "Test clerk", "")
    flow.reject(invoice, revision, "Test clerk", "Supplier figures need clarification.")
    assert flow.detail(invoice)["status"] == "REJECTED"


def test_warnings_require_permission_acknowledgement_and_reason(flow, clean):
    invoice = submit(flow)
    clean[0]["po"] = None
    revision = save(flow, invoice, clean)
    with pytest.raises(ReviewError, match="Explicitly"):
        flow.approve(invoice, revision, "Test clerk", True, False)
    flow.cfg = replace(flow.cfg, require_warning_override=True)
    with pytest.raises(ReviewError, match="policy"):
        flow.approve(invoice, revision, "Test clerk", True, True, "Actual decision")
    flow.cfg = replace(flow.cfg, allow_override=True)
    with pytest.raises(ReviewError, match="reason"):
        flow.approve(invoice, revision, "Test clerk", True, True)
    flow.approve(invoice, revision, "Test clerk", True, True, "Council-approved PO exception.")
    assert flow.store.rows("SELECT reviewer FROM audit_events WHERE event='Override'") == [{"reviewer": "Test clerk"}]


def test_exact_repeat_and_concurrency(flow):
    payload = (SAMPLES / "CLEAN_INVOICE.pdf").read_bytes()
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda n: flow.ingest(f"copy-{n}.pdf", payload), range(4)))
    assert len({item[0] for item in results}) == 1 and sum(item[1] for item in results) == 3
    assert len(flow.store.rows("SELECT * FROM documents")) == 1
    assert len(flow.store.rows("SELECT * FROM invoices")) == 1
    assert len(flow.store.rows("SELECT * FROM audit_events WHERE details LIKE '%Exact SHA-256%'")) == 3
    assert not list(flow.store.documents.glob("*.tmp"))


def test_identity_duplicate_and_decision(flow, clean):
    first = submit(flow)
    rev = save(flow, first, clean)
    second = submit(flow, "DUPLICATE_INVOICE.pdf")
    clean[0]["number"] = "NQ 2025 0042"
    second_rev = save(flow, second, clean)
    match = flow.detail(second)["matches"][0]
    assert match["classification"] == "CONFIRMED_DUPLICATE" and match["matched_id"] == first
    flow.approve(first, rev, "Test clerk", True, False)
    with pytest.raises(ReviewError, match="duplicate"):
        flow.approve(second, second_rev, "Test clerk", True, False)
    with pytest.raises(ReviewError, match="confirmed"):
        flow.decide(second, match["id"], "different", "Test clerk", "Reason")
    flow.decide(second, match["id"], "duplicate", "Test clerk", "Same printed identity.")
    assert flow.detail(second)["status"] == "DUPLICATE"
    assert flow.store.rows("SELECT decision FROM duplicate_decisions") == [{"decision": "duplicate"}]


def test_potential_match_decision_and_history(flow, clean):
    save(flow, submit(flow), clean)
    invoice = submit(flow, "MESSY_INVOICE.pdf")
    fields, lines = clean
    fields["number"] = "NQ-2025-0043"
    revision = save(flow, invoice, clean)
    match = flow.detail(invoice)["matches"][0]
    assert match["classification"] == "POTENTIAL_DUPLICATE"
    with pytest.raises(ReviewError, match="duplicate"):
        flow.approve(invoice, revision, "Test clerk", True, False)
    flow.decide(invoice, match["id"], "different", "Test clerk", "Verified separate supplies.")
    fields["number"] = "NQ-2025-0044"
    revision = save(flow, invoice, clean)
    new_match = flow.detail(invoice)["matches"][0]
    assert new_match["id"] != match["id"] and not new_match["decision"]
    flow.decide(invoice, new_match["id"], "different", "Test clerk", "Verified new invoice number.")
    flow.approve(invoice, revision, "Test clerk", True, False)
    assert len(flow.store.rows("SELECT * FROM duplicate_matches")) == 2


def test_stale_corrections_and_explicit_attestation(flow, clean):
    invoice = submit(flow)
    revision = save(flow, invoice, clean)
    with pytest.raises(ReviewError, match="changed"):
        flow.correct(invoice, 0, *clean, "Test clerk")
    with pytest.raises(ReviewError, match="original"):
        flow.approve(invoice, revision, "Test clerk", False, False)


def test_transactions_foreign_keys_and_parameterization(flow):
    with pytest.raises(RuntimeError):
        with flow.store.connection(write=True) as conn:
            audit(conn, None, "Rollback test", "Test clerk")
            raise RuntimeError("Rollback")
    assert not flow.store.rows("SELECT * FROM audit_events")
    with pytest.raises(sqlite3.IntegrityError):
        with flow.store.connection(write=True) as conn:
            audit(conn, 999, "Invalid reference", "Test clerk")
    invoice = submit(flow)
    payload = "Reviewer'); DROP TABLE invoices; --"
    flow.comment(invoice, payload, payload)
    assert flow.store.rows("SELECT comment FROM review_comments WHERE reviewer=?", (payload,))[0]["comment"] == payload
    assert flow.store.rows("SELECT id FROM invoices") == [{"id": invoice}]


def test_public_demo_rejects_arbitrary_upload(flow):
    flow.cfg = replace(flow.cfg, demo_public=True)
    path = SAMPLES / "CLEAN_INVOICE.pdf"
    with pytest.raises(ReviewError, match="bundled"):
        flow.ingest(path.name, path.read_bytes())
    assert flow.sample(path)[0] == 1


def test_optional_po_warning_can_be_acknowledged(flow, clean):
    invoice = submit(flow)
    clean[0]["po"] = None
    revision = save(flow, invoice, clean)
    flow.approve(invoice, revision, "Test clerk", True, True)
    assert flow.detail(invoice)["status"] == "APPROVED"
    assert flow.store.rows("SELECT event FROM audit_events WHERE event='Warnings acknowledged'")


def test_structured_evidence_survives_corrections(flow, clean, monkeypatch):
    from models.invoice import Evidence, Invoice

    original = Invoice(number=Evidence(value="NQ-2025-004X", page=1))
    monkeypatch.setattr("services.ai.extract", lambda *_: original)
    invoice = submit(flow)
    assert flow.detail(invoice)["source"] == "Ollama"
    assert flow.detail(invoice)["fields"]["number"] == "NQ-2025-004X"
    save(flow, invoice, clean)
    outcome = flow.detail(invoice)
    assert outcome["fields"]["number"] == "NQ-2025-0042"
    assert outcome["evidence"]["number"] == {"value": "NQ-2025-004X", "page": 1}


@pytest.mark.parametrize(("filename", "printed", "fields", "expected_rule"), [
    ("MESSY_INVOICE.pdf", ("4 Nov / 25", "APW-81"),
     {"supplier": "Alder Paper Workshop Ltd", "number": "APW-81",
      "invoice_date": "4 Nov / 25", "currency": "USD"}, "date.invoice_date"),
    ("MISSING_FIELDS.pdf", ("Brook Meter Service Ltd", "Grand total: INR 132.00"),
     {"supplier": "Brook Meter Service Ltd", "number": None, "due_date": None}, "required.number"),
    ("AMBIGUOUS_INVOICE.pdf", ("Grand total: USD 132.00", "Grand total: USD 172.00"),
     {"supplier": "Sable Paving Ltd", "number": "SP-055", "currency": "USD", "total": None}, "required.total"),
])
def test_review_of_difficult_printed_invoices(flow, clean, filename, printed, fields, expected_rule):
    invoice = submit(flow, filename)
    item = flow.detail(invoice)
    text = "\n".join(page["text"] for page in item["document"]["pages"])
    assert all(value in text for value in printed)
    assert item["source"] == "Manual entry"
    clean[0].update(fields)
    revision = save(flow, invoice, clean)
    rules = flow.detail(invoice)["rules"]
    assert any(rule["id"] == expected_rule and rule["level"] == "FAIL" for rule in rules)
    with pytest.raises(ReviewError, match="critical"):
        flow.approve(invoice, revision, "Test clerk", True, True)

def test_potential_match_audit_ids_are_distinct(flow, clean):
    submit(flow, "ARITHMETIC_ERROR.pdf")

    original = submit(flow, "CLEAN_INVOICE.pdf")
    save(flow, original, clean)

    current = submit(flow, "MESSY_INVOICE.pdf")
    clean[0]["number"] = "NQ-2025-0043"
    save(flow, current, clean)

    matches = flow.detail(current)["matches"]
    assert len(matches) == 1
    assert matches[0]["matched_id"] == original

    events = flow.store.rows(
        """SELECT details FROM audit_events
           WHERE invoice_id=? AND event='Duplicate detection'
           ORDER BY id DESC""",
        (current,),
    )

    assert events
    details = json.loads(events[0]["details"])
    assert details["match_record_ids"] == [matches[0]["id"]]
    assert details["matched_invoice_ids"] == [original]
    assert details["match_record_ids"] != details["matched_invoice_ids"]