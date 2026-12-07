import os
from dataclasses import replace
from shutil import which

import pymupdf
import pytest
from PIL import Image

from conftest import SAMPLES
from services.documents import DocumentError, extract, preprocess, validate_file


def test_pdf_and_multiple_pages(cfg):
    with pymupdf.open(SAMPLES / "CLEAN_INVOICE.pdf") as original, pymupdf.open() as multi:
        multi.insert_pdf(original)
        multi.insert_pdf(original)
        data = multi.tobytes()
    ext, digest = validate_file("two.pdf", data, cfg)
    report = extract(data, ext, cfg)
    assert len(digest) == 64 and report["processed"] == 2 and report["success"]
    assert [p["number"] for p in report["pages"]] == [1, 2]
    assert all("NQ-2025-0042" in p["text"] and p["method"] == "PDF text" for p in report["pages"])
    with pytest.raises(DocumentError, match="pages"):
        validate_file("two.pdf", data, replace(cfg, max_pages=1))


@pytest.mark.parametrize(("name", "data"), [("foo.txt", b"invoice"), ("e.pdf", b""),
                                            ("fake.pdf", b"abc"), ("bad.png", b"bad"),
                                            ("large.png", b"x" * (1024**2 + 1))])
def test_invalid_upload(cfg, name, data):
    with pytest.raises(DocumentError):
        validate_file(name, data, replace(cfg, max_mb=1))


def test_preprocess():
    assert preprocess(Image.new("RGB", (700, 300))).mode == "L"
    assert preprocess(Image.new("RGB", (700, 300))).size == (1400, 600)


def test_ocr_missing(cfg):
    data = (SAMPLES / "SCANNED_INVOICE.png").read_bytes()
    report = extract(data, "png", replace(cfg, ocr="missing-ocr-for-test"))
    assert report["failed_pages"] == [1] and report["empty_pages"] == [1]
    assert "Install Tesseract" in report["pages"][0]["error"]


@pytest.mark.parametrize("filename", ["SCANNED_INVOICE.pdf", "SCANNED_INVOICE.png"])
def test_real_ocr(cfg, filename):
    if os.getenv("SKIP_REAL_OCR") or not which(cfg.ocr):
        pytest.skip("External OCR disabled or Tesseract missing")
    data = (SAMPLES / filename).read_bytes()
    ext, _ = validate_file(filename, data, cfg)
    report = extract(data, ext, cfg)
    assert report["success"] and report["method"] == "OCR"
    page = report["pages"][0]
    assert "Birch Relay Company" in page["text"] and "BRC-2025-071" in page["text"]
    assert 0 <= page["confidence"] <= 100


def test_jpeg_content_check(tmp_path, cfg):
    path = tmp_path / "fixture.jpeg"
    Image.new("RGB", (100, 100), "white").save(path)
    data = path.read_bytes()
    assert validate_file(path.name, data, cfg)[0] == "jpeg"
    with pytest.raises(DocumentError, match="do not match"):
        validate_file("renamed.png", data, cfg)
