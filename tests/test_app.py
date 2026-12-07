from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def test_all_empty_pages_and_demo_privacy(tmp_path, monkeypatch):
    monkeypatch.setenv("CIVIC_STORAGE", str(tmp_path))
    monkeypatch.setenv("PUBLIC_DEMO", "true")
    app = AppTest.from_file(str(ROOT / "app.py")).run()
    assert not app.exception
    pages = {
        "Upload Invoice": "Upload invoice",
        "Invoice Review": "Invoice review",
        "Invoice Register": "Invoice register",
        "Duplicate Detection": "Duplicate detection",
        "Audit Trail": "Audit trail",
        "Questions & Assumptions": "Questions & assumptions",
        "System Health": "System health",
    }
    for name, heading in pages.items():
        app.radio(key="page").set_value(name).run()
        assert not app.exception
        assert app.title[0].value == heading
        if name == "Upload Invoice":
            assert len(app.get("file_uploader")) == 0
            assert app.button[0].disabled
    assert app.dataframe[0].value.loc[3, "Status"] == "Disabled in public demo"


def test_dashboard_keeps_currencies_separate():
    from components.views import amounts

    rows = [{"fields": {"currency": "USD", "total": "120.50"}},
            {"fields": {"currency": "INR", "total": "5.20"}},
            {"fields": {"currency": "INR", "total": "26.10"}},
            {"fields": {"currency": "USD", "total": None}}]
    assert amounts(rows) == "INR 31.30 · USD 120.50"


def test_document_markdown_is_inert():
    from components.views import inline_text

    raw = "![remote image](https://example.com/img)\n<iframe>"
    escaped = inline_text(raw)
    assert escaped.startswith(r"\!\[remote image\]\(")
    assert r"\<iframe\>" in escaped and "\n" not in escaped


def test_register_amount_keeps_decimal_precision():
    from components.views import present

    amount = "12000000000000.12345678"
    rows = [{"id": 1, "status": "NEEDS_REVIEW", "fields": {"currency": "USD", "total": amount}}]
    assert present(rows)[0]["Amount"] == amount
