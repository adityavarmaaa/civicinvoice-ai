import os
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()
VERSION = "1.0.0"


def flag(name):
    return os.getenv(name, "false").lower() == "true"


@dataclass(frozen=True)
class Settings:
    storage: Path = field(default_factory=lambda: Path(os.getenv("CIVIC_STORAGE", "runtime")))
    max_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "15")))
    max_pages: int = field(default_factory=lambda: int(os.getenv("MAX_PAGES", "25")))
    processing_seconds: int = field(default_factory=lambda: int(os.getenv("PROCESSING_SECONDS", "90")))
    ollama_url: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
    model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "qwen2.5:3b"))
    timeout: int = field(default_factory=lambda: int(os.getenv("OLLAMA_TIMEOUT", "90")))
    ocr: str = field(default_factory=lambda: os.getenv("TESSERACT_CMD", "tesseract"))
    ocr_lang: str = field(default_factory=lambda: os.getenv("OCR_LANG", "eng"))
    tolerance: Decimal = field(default_factory=lambda: Decimal(os.getenv("ROUNDING_TOLERANCE", "0.02")))
    unusual_amount: Decimal = field(default_factory=lambda: Decimal(os.getenv("UNUSUAL_AMOUNT", "50000")))
    require_po: bool = field(default_factory=lambda: flag("REQUIRE_PO"))
    require_due: bool = field(default_factory=lambda: flag("REQUIRE_DUE_DATE"))
    gstin: bool = field(default_factory=lambda: flag("CHECK_GSTIN"))
    require_warning_override: bool = field(default_factory=lambda: flag("WARNINGS_REQUIRE_OVERRIDE"))
    allow_override: bool = field(default_factory=lambda: flag("ALLOW_WARNING_OVERRIDE"))
    demo_public: bool = field(default_factory=lambda: flag("PUBLIC_DEMO"))
    reviewer: str = field(default_factory=lambda: os.getenv("DEMO_REVIEWER", "Demo clerk"))

    def __post_init__(self):
        url = urlsplit(self.ollama_url)
        if url.scheme != "http" or url.hostname not in ("localhost", "127.0.0.1", "::1") or url.username or url.password or url.path not in ("", "/") or url.query or url.fragment:
            raise ValueError("OLLAMA_BASE_URL must specify an HTTP loopback server.")
        if min(self.max_mb, self.max_pages, self.processing_seconds, self.timeout) < 1:
            raise ValueError("Processing limits must be positive.")
        if not self.tolerance.is_finite() or not self.unusual_amount.is_finite() or min(self.tolerance, self.unusual_amount) < 0:
            raise ValueError("Financial thresholds must be finite and nonnegative.")
