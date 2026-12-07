import re
import time
from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from shutil import which

import pymupdf
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError

IMAGE_PIXELS = 24_000_000
EXTENSIONS = {"pdf": "PDF", "png": "PNG", "jpg": "JPEG", "jpeg": "JPEG"}
Image.MAX_IMAGE_PIXELS = IMAGE_PIXELS


class DocumentError(ValueError):
    pass


def validate_file(name, data, cfg):
    ext = Path(name).suffix.lower().lstrip(".")
    if ext not in EXTENSIONS:
        raise DocumentError("Select a PDF, PNG, JPG or JPEG.")
    if not data or len(data) > cfg.max_mb * 1024**2:
        raise DocumentError(f"File must contain data and be at most {cfg.max_mb} MB.")
    try:
        if ext == "pdf":
            if not data.startswith(b"%PDF-"):
                raise DocumentError("File contents do not match PDF.")
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                if doc.needs_pass:
                    raise DocumentError("Remove the PDF password before uploading.")
                if not 1 <= len(doc) <= cfg.max_pages:
                    raise DocumentError(f"PDF must contain 1–{cfg.max_pages} pages.")
        else:
            with Image.open(BytesIO(data), formats=[EXTENSIONS[ext]]) as image:
                if image.width * image.height > IMAGE_PIXELS or getattr(image, "n_frames", 1) != 1:
                    raise DocumentError("Use a single image with at most 24 megapixels.")
                image.verify()
            with Image.open(BytesIO(data), formats=[EXTENSIONS[ext]]) as image:
                image.load()
    except (RuntimeError, OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise DocumentError("File contents are damaged or do not match the extension.") from exc
    return ext, sha256(data).hexdigest()


@dataclass
class Page:
    number: int
    text: str
    method: str
    confidence: float | None = None
    error: str | None = None


def preprocess(image):
    gray = ImageOps.autocontrast(ImageOps.exif_transpose(image).convert("L"))
    if gray.width < 1200 and max(gray.size) <= 3600:
        gray = gray.resize(tuple(d * 2 for d in gray.size), Image.Resampling.LANCZOS)
    return gray


def ocr_page(image, page, cfg, deadline):
    if not which(cfg.ocr):
        return Page(page, "", "OCR", error="Install Tesseract and set TESSERACT_CMD or add it to PATH.")
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        return Page(page, "", "OCR", error="Document processing time limit reached.")
    pytesseract.pytesseract.tesseract_cmd = cfg.ocr
    try:
        result = pytesseract.image_to_data(
            preprocess(image), lang=cfg.ocr_lang, config="--psm 3",
            output_type=pytesseract.Output.DICT, timeout=seconds,
        )
    except (RuntimeError, OSError) as exc:
        message = "OCR timed out." if "timeout" in str(exc).lower() else "OCR failed. Check the Tesseract installation and OCR_LANG language data."
        return Page(page, "", "OCR", error=message)
    lines = {}
    confidence = []
    for index, token in enumerate(result["text"]):
        if token.strip():
            key = tuple(result[k][index] for k in ("block_num", "par_num", "line_num"))
            lines.setdefault(key, []).append(token)
            score = float(result["conf"][index])
            if score >= 0:
                confidence.append(score)
    return Page(page, "\n".join(" ".join(words) for words in lines.values()), "OCR",
                round(sum(confidence) / len(confidence), 1) if confidence else None)


def scale_for(page, desired):
    return min(desired, 2400 / max(page.rect.width, page.rect.height, 1))


def extract(data, ext, cfg):
    start = time.monotonic()
    deadline = start + cfg.processing_seconds
    pages = []
    if ext == "pdf":
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            for index, page in enumerate(doc, 1):
                if time.monotonic() >= deadline:
                    pages.append(Page(index, "", "Unprocessed", error="Document processing time limit reached."))
                    continue
                try:
                    raw = page.get_text(sort=True).strip()
                    if len(re.findall(r"[^\W_]", raw)) >= 45 and "\ufffd" not in raw:
                        pages.append(Page(index, raw, "PDF text"))
                    else:
                        scale = scale_for(page, 2.5)
                        pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                        result = ocr_page(Image.frombytes("RGB", (pix.width, pix.height), pix.samples), index, cfg, deadline)
                        if raw and not result.text:
                            result.text = raw
                            result.method = "Partial PDF text"
                        pages.append(result)
                except (RuntimeError, ValueError):
                    pages.append(Page(index, "", "Unprocessed", error="PDF page could not be read or rendered."))
    else:
        with Image.open(BytesIO(data), formats=[EXTENSIONS[ext]]) as image:
            pages.append(ocr_page(image, 1, cfg, deadline))
    return {
        "pages": [asdict(page) for page in pages],
        "method": " + ".join(sorted({page.method for page in pages})),
        "count": len(pages),
        "processed": sum(page.error is None for page in pages),
        "failed_pages": [page.number for page in pages if page.error],
        "empty_pages": [page.number for page in pages if not page.text],
        "seconds": round(time.monotonic() - start, 2),
        "success": all(page.text and not page.error for page in pages),
    }


def preview(path, ext, page):
    if ext == "pdf":
        with pymupdf.open(path) as doc:
            selected = doc[page - 1]
            scale = scale_for(selected, 1.5)
            return selected.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False).tobytes("png")
    with Image.open(path, formats=[EXTENSIONS[ext]]) as image:
        oriented = ImageOps.exif_transpose(image).convert("RGB")
        oriented.thumbnail((1600, 1600))
        stream = BytesIO()
        oriented.save(stream, "PNG")
        return stream.getvalue()
