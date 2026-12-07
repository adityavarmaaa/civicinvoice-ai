from pathlib import Path

import pytest

from config.settings import Settings
from database.store import Store
from models.invoice import FIELDS
from services.ai import AIError
from services.workflow import Workflow

SAMPLES = Path(__file__).resolve().parents[1] / "sample_invoices"


@pytest.fixture
def cfg(tmp_path):
    return Settings(storage=tmp_path, ollama_url="http://127.0.0.1:1", timeout=1)


@pytest.fixture
def flow(cfg, monkeypatch):
    def unavailable(*args):
        raise AIError("Ollama unavailable for this test.")
    monkeypatch.setattr("services.ai.extract", unavailable)
    store = Store(cfg.storage)
    store.initialize()
    return Workflow(store, cfg)


@pytest.fixture
def clean():
    fields = dict.fromkeys(FIELDS)
    fields.update(supplier="North Quay Fabrication Ltd", number="NQ-2025-0042", total="132.00",
                  subtotal="120.00", tax="12.00", currency="INR", po="PO-4023",
                  invoice_date="2025-11-04", due_date="2025-12-04")
    lines = [
        {"description": "Street sign brackets", "quantity": "2", "unit_price": "50.00",
         "tax_rate": "10", "line_total": "100.00"},
        {"description": "Fixing kits", "quantity": "1", "unit_price": "20.00",
         "tax_rate": "10", "line_total": "20.00"},
    ]
    return fields, lines
