"""Lean Model Context Protocol (MCP) server exposing Guardião PMOC core capabilities.

Replicable FDE Phase 2 asset:
Plug the exact same extraction, deterministic IPCA lag calculation, and service-order
audit tools into Claude Desktop, Cursor, or another client's workflow without rewriting
the UI. Strictly read-only (zero ERP writes) and human-in-the-loop.

Run locally via stdio:
    backend/.venv/bin/python -m src.mcp_server
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from src.extractor import extract_contract_clauses as _extract_contract_clauses
from src.rules_engine import audit_service_order as _audit_service_order
from src.rules_engine import check_ipca_lag as _check_ipca_lag

mcp = FastMCP(
    name="climaforte-guardiao-pmoc",
    instructions=(
        "Ferramentas read-only e auditáveis para análise de contratos PMOC (HVAC). "
        "Regras de ouro: (1) nunca executar escrita em ERP; (2) toda extração requer "
        "revisão humana jurídica com citação de página; (3) cálculos financeiros e de IPCA "
        "são sempre executados em Python determinístico."
    ),
)


@mcp.tool()
def extract_contract_clauses(pdf_path: str) -> dict[str, Any]:
    """Extract structured PMOC clauses with mandatory page/excerpt citations and LGPD PII scrubbing.

    Args:
        pdf_path: Path to a local contract PDF file (native, noisy OCR, or scanned).
    """
    path = Path(pdf_path).expanduser().resolve()
    if not path.is_file():
        return {"error": f"Arquivo PDF não encontrado: {pdf_path}"}
    if path.suffix.lower() != ".pdf":
        return {"error": f"Extensão inválida (esperado .pdf): {path.name}"}
    return _extract_contract_clauses(path.read_bytes(), path.name)


@mcp.tool()
def check_ipca_lag(
    contract_json: str,
    reference_date: str = "2027-01-01",
    annual_rate: float = 0.051,
) -> dict[str, Any]:
    """Deterministically calculate overdue compounded IPCA cycles and monthly revenue loss.

    Args:
        contract_json: JSON string with `mensalidade_atual_rs`, `mes_aniversario_reajuste`,
            `ano_ultimo_reajuste`, and optional `data_inicio` / `indice_reajuste`.
        reference_date: ISO date (YYYY-MM-DD) used as reference. Defaults to 2027-01-01.
        annual_rate: Annual index rate as decimal (0.051 = 5.1% a.a.).
    """
    try:
        contract = json.loads(contract_json)
    except json.JSONDecodeError as exc:
        return {"error": f"JSON inválido em contract_json: {exc}"}
    return _check_ipca_lag(contract, ref_date=reference_date, annual_rate=annual_rate)


@mcp.tool()
def audit_service_order(
    service_order_json: str,
    contract_json: str,
    visits_in_month: int = 1,
) -> dict[str, Any]:
    """Audit a PMOC service order deterministically against contract rules (read-only).

    Args:
        service_order_json: JSON string with `os_num`, `tipo_os_auvo`, `tag_equipamento`,
            `descricao_tecnico`, and `peca_custo_est_rs`.
        contract_json: JSON string containing approved contract rules (`cobertura_pecas`,
            `franquia_corretivas_mes`, `taxa_visita_excedente_rs`, `equipamentos_anexo`).
        visits_in_month: Corrective visit ordinal in the current month (1-indexed).
    """
    try:
        wo = json.loads(service_order_json)
        contract = json.loads(contract_json)
    except json.JSONDecodeError as exc:
        return {"error": f"JSON inválido: {exc}"}
    return _audit_service_order(wo, contract, visitas_mes_atual=max(1, int(visits_in_month)))


if __name__ == "__main__":
    mcp.run(transport="stdio")
