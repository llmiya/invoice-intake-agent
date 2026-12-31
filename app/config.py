from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"

# Load the local .env file (git-ignored) so DEEPSEEK_API_KEY never has to be
# exported manually. Existing environment variables win over .env values.
load_dotenv(PROJECT_ROOT / ".env")


def _env_flag(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    llm_provider: str = os.getenv("LLM_PROVIDER", "deepseek")
    model_name: str = os.getenv("MODEL_NAME", "deepseek-chat")
    deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
    deepseek_base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    vision_model: str = os.getenv("VISION_MODEL", "deepseek-flash")
    vision_review_enabled: bool = _env_flag("VISION_REVIEW_ENABLED", False)
    vision_min_ocr_chars: int = int(os.getenv("VISION_MIN_OCR_CHARS", "200"))
    max_pdf_pages: int = int(os.getenv("PDF_MAX_PAGES", "50"))
    max_pdf_render_pixels: int = int(
        os.getenv("PDF_MAX_RENDER_PIXELS", "100000000")
    )
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'app.db'}")


settings = Settings()
