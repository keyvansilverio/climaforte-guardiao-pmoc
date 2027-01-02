"""Core reusable FDE modules for Guardião de Contratos PMOC (ClimaForte).

Occam's Razor design — zero web framework or database coupling:
- `extractor.py`: PDF/OCR-fallback ingestion + LGPD PII scrubbing + strict JSON Schema outputs.
- `rules_engine.py`: Pure deterministic Python engine (dates, validity, IPCA lag, exclusions).
- `mcp_server.py`: Model Context Protocol (MCP) server exposing the core tools for reuse.
"""

from src.extractor import (
    CitacaoClausula,
    ContractExtractionSchema,
    extract_contract_clauses,
    scrub_pii,
    scrub_pii_with_count,
)
from src.rules_engine import (
    audit_service_order,
    check_contract_validity,
    check_ipca_lag,
    compute_semaforo_cobertura,
)

__all__ = [
    "CitacaoClausula",
    "ContractExtractionSchema",
    "audit_service_order",
    "check_contract_validity",
    "check_ipca_lag",
    "compute_semaforo_cobertura",
    "extract_contract_clauses",
    "scrub_pii",
    "scrub_pii_with_count",
]
