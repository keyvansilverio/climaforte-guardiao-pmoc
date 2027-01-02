"""Thin adapter delegating PDF extraction & LGPD PII scrubbing to `src.extractor` (Single Source of Truth)."""

from __future__ import annotations

import sys
from typing import Any

from app.config import REPO_ROOT, settings

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.extractor import (  # noqa: E402
    extract_contract_clauses,
    get_extraction_json_schema,
    scrub_pii,
    scrub_pii_with_count,
)


def extract_contract_from_pdf(pdf_bytes: bytes, filename: str) -> dict[str, Any]:
    """Extract structured PMOC contract rules using runtime settings (ZDR or local mock)."""
    api_key = "" if settings.USE_MOCK_LLM else (settings.ANTHROPIC_API_KEY or "")
    return extract_contract_clauses(
        pdf_bytes=pdf_bytes,
        filename=filename,
        api_key=api_key,
        model=settings.LLM_MODEL,
    )


__all__ = [
    "extract_contract_from_pdf",
    "get_extraction_json_schema",
    "scrub_pii",
    "scrub_pii_with_count",
]
