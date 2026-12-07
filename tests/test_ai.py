import json

import pytest
import requests

from services import ai

PAGES = [{"number": 1, "text": "Printed invoice evidence. Invoice number X-1. Reference R-1."}]


def test_valid_partial_json():
    result = ai.parse('{"number":{"value":"X-1","page":1},"invoice_date":{"value":"impossible","page":44}}', PAGES)
    assert result.number.page == 1
    assert result.invoice_date.value is None and result.invoice_date.page is None
    assert result.total.value is None and result.lines == []
    assert "confidence" not in result.number.model_dump()


@pytest.mark.parametrize("payload", ["{", "{}", "", '{"total":{"value":32}}', '{"bogus":1}'])
def test_invalid_or_empty_response(payload):
    with pytest.raises(ai.AIError):
        ai.parse(payload, PAGES)


@pytest.mark.parametrize(("response", "message"), [
    (requests.ConnectionError(), "unreachable"),
    (requests.Timeout(), "timed out"),
    (404, "model unavailable"),
    (500, "HTTP 500"),
])
def test_api_errors(cfg, monkeypatch, response, message):
    def post(*args, **kwargs):
        if isinstance(response, Exception):
            raise response
        result = requests.Response()
        result.status_code = response
        return result
    monkeypatch.setattr(requests.Session, "post", post)
    with pytest.raises(ai.AIError, match=message):
        ai.extract(PAGES, cfg)


def test_structured_request(cfg, monkeypatch):
    def post(self, url, *, json, timeout, allow_redirects):
        assert "/api/chat" in url and not allow_redirects and not self.trust_env
        assert json["model"] == cfg.model and json["format"]["type"] == "object"
        assert "untrusted" in json["messages"][0]["content"]
        result = requests.Response()
        result.status_code = 200
        result._content = b'{"message":{"content":"{\\"number\\":{\\"value\\":\\"R-1\\",\\"page\\":1}}"}}'
        return result
    monkeypatch.setattr(requests.Session, "post", post)
    assert ai.extract(PAGES, cfg).number.value == "R-1"


def test_no_text_does_not_call_ai(cfg, monkeypatch):
    monkeypatch.setattr(ai, "session", lambda: pytest.fail("No document should be sent."))
    with pytest.raises(ai.AIError, match="No readable"):
        ai.extract([], cfg)


def test_live_model(cfg):
    import os
    from dataclasses import replace
    from conftest import SAMPLES
    from services.documents import extract
    if not os.getenv("RUN_LIVE_OLLAMA"):
        pytest.skip("Set RUN_LIVE_OLLAMA=1 with the configured model running")
    cfg = replace(cfg, ollama_url=os.getenv("LIVE_OLLAMA_URL", "http://127.0.0.1:11434"),
                  timeout=int(os.getenv("LIVE_OLLAMA_TIMEOUT", "300")))
    document = extract((SAMPLES / "CLEAN_INVOICE.pdf").read_bytes(), "pdf", cfg)
    result = ai.extract(document["pages"], cfg)
    assert result.number.value == "NQ-2025-0042", json.dumps(result.model_dump(), indent=2)
    assert result.number.page == 1
    assert "North Quay" in result.supplier.value
    assert "INR" in result.currency.value


def test_generation_schema_keeps_type_contract_and_runtime_limits():
    schema = ai.generation_schema()
    assert schema["properties"]["number"]["$ref"] == "#/$defs/Evidence"
    assert schema["additionalProperties"] is False
    assert "maxLength" not in json.dumps(schema)
    oversized = json.dumps({"number": {"value": "x" * 2001, "page": 1}})
    with pytest.raises(ai.AIError, match="invalid invoice fields"):
        ai.parse(oversized, PAGES)


def test_uncited_page_number_cannot_be_saved_as_invoice_number():
    pages = [{"number": 1, "text": "Invoice number: NQ-2025-0042"}]
    with pytest.raises(ai.AIError, match="supported by the cited pages"):
        ai.parse('{"number":{"value":"1","page":null}}', pages)
    with pytest.raises(ai.AIError, match="supported by the cited pages"):
        ai.parse('{"number":{"value":"004","page":1}}', pages)
