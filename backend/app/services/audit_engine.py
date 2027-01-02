"""Thin adapter delegating deterministic rules to `src.rules_engine` (Single Source of Truth).

Adds SQLAlchemy ORM batch orchestration (`apply_audit_to_work_order`, `audit_all_work_orders`)
and optional Claude Layer-2 semantic enrichment when `ANTHROPIC_API_KEY` is configured.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.config import REPO_ROOT, settings
from app.database import (
    Contract,
    WorkOrder,
    get_contract_by_id,
    get_corrective_visit_ordinal,
    list_work_orders,
)
from app.schemas import AuditRunResult

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.rules_engine import (  # noqa: E402
    MARKUP_PECAS_COMERCIAL,
    audit_service_order,
    build_contract_whatsapp_template,
    build_ipca_notification_text,
    check_contract_validity,
    check_ipca_lag,
    compute_semaforo_cobertura,
    format_brl,
)

logger = logging.getLogger(__name__)


def calculate_ipca_status(
    contract: Any,
    ref_date: date | None = None,
    annual_rate: float | None = None,
) -> dict[str, Any]:
    """Delegate deterministic IPCA lag calculation to `src.rules_engine.check_ipca_lag`."""
    return check_ipca_lag(
        contract,
        ref_date=ref_date or settings.reference_date,
        annual_rate=annual_rate if annual_rate is not None else settings.IPCA_ANNUAL_RATE,
    )


def _optional_llm_enrich(wo: Any, contract: Any, result: dict[str, Any]) -> dict[str, Any]:
    """Optional semantic check for ambiguous technician free text when API key is enabled."""
    if settings.USE_MOCK_LLM or result["faturavel_extra"]:
        return result
    try:
        import anthropic

        client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
        payload = {
            "os_num": getattr(wo, "os_num", None) if not isinstance(wo, dict) else wo.get("os_num"),
            "descricao_tecnico": (
                getattr(wo, "descricao_tecnico", "")
                if not isinstance(wo, dict)
                else wo.get("descricao_tecnico", "")
            ),
            "peca_custo_est_rs": float(
                (
                    getattr(wo, "peca_custo_est_rs", 0.0)
                    if not isinstance(wo, dict)
                    else wo.get("peca_custo_est_rs", 0.0)
                )
                or 0.0
            ),
        }
        prompt = (
            "Analise apenas se há indício implícito de dano por terceiro, equipamento fora do "
            "anexo ou peça excluída. Responda JSON: "
            '{"flag": bool, "motivo": string, "clausula": string}\n'
            f"{json.dumps(payload, ensure_ascii=False)}"
        )
        resp = client.messages.create(
            model=settings.LLM_MODEL,
            max_tokens=200,
            system="Auditor PMOC read-only. Retorne apenas JSON válido.",
            messages=[{"role": "user", "content": prompt}],
        )
        raw = "".join(
            block.text for block in resp.content if getattr(block, "type", "") == "text"
        ).strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.DOTALL).strip()
        parsed = json.loads(raw)
        if parsed.get("flag"):
            result = {
                **result,
                "faturavel_extra": True,
                "motivo_resumido": parsed.get("motivo") or "Indício sinalizado por IA para revisão humana.",
                "clausula_referencia": parsed.get("clausula") or "Revisão Contratual",
                "alertas_regra": [*result["alertas_regra"], "IA_REVISAO_SUGERIDA"],
                "human_review_required": True,
            }
    except Exception as exc:
        logger.warning("Optional LLM audit enrichment skipped: %s", exc)
    return result


def audit_work_order(wo: Any, contract: Any, visitas_mes_atual: int) -> dict[str, Any]:
    """Run deterministic `src.rules_engine.audit_service_order` (+ optional LLM enrichment)."""
    result = audit_service_order(wo, contract, visitas_mes_atual=visitas_mes_atual)
    return _optional_llm_enrich(wo, contract, result)


def apply_audit_to_work_order(
    wo: WorkOrder,
    contract: Contract,
    visitas_mes_atual: int,
) -> dict[str, Any]:
    """Run hybrid audit on a WorkOrder ORM instance and mutate its audit columns."""
    result = audit_work_order(wo, contract, visitas_mes_atual=visitas_mes_atual)
    wo.faturavel_extra = bool(result["faturavel_extra"])
    wo.valor_estimado_faturavel_rs = float(result["valor_estimado_faturavel_rs"])
    wo.motivo_resumido = result["motivo_resumido"]
    wo.categoria_motivo = result["categoria_motivo"]
    wo.clausula_referencia = result["clausula_referencia"]
    wo.alertas_regra_json = list(result["alertas_regra"])
    wo.texto_orcamento_whatsapp = result["texto_orcamento_whatsapp"]
    wo.auditado_em = datetime.now(timezone.utc)

    if not wo.faturavel_extra and wo.status_faturamento == "PENDENTE":
        wo.status_faturamento = "NAO_FATURAVEL"
    elif wo.faturavel_extra and wo.status_faturamento == "NAO_FATURAVEL":
        wo.status_faturamento = "PENDENTE"

    return result


def audit_all_work_orders(db: Session) -> AuditRunResult:
    """Re-run the hybrid audit engine across every work order in the database."""
    orders = list_work_orders(db)
    now = datetime.now(timezone.utc)
    total_billable = 0
    total_value = 0.0

    for wo in orders:
        contract = get_contract_by_id(db, wo.contract_id)
        if not contract:
            continue
        ordinal = get_corrective_visit_ordinal(db, wo.contract_id, wo.os_num)
        res = apply_audit_to_work_order(wo, contract, visitas_mes_atual=ordinal)
        if res["faturavel_extra"]:
            total_billable += 1
            total_value += float(res["valor_estimado_faturavel_rs"])

    db.commit()

    return AuditRunResult(
        total_auditadas=len(orders),
        total_faturaveis_extra=total_billable,
        valor_total_estimado_rs=round(total_value, 2),
        modo_auditoria="mock_local" if settings.USE_MOCK_LLM else "ia_conectada",
        auditado_em=now,
    )


__all__ = [
    "MARKUP_PECAS_COMERCIAL",
    "apply_audit_to_work_order",
    "audit_all_work_orders",
    "audit_work_order",
    "build_contract_whatsapp_template",
    "build_ipca_notification_text",
    "calculate_ipca_status",
    "check_contract_validity",
    "compute_semaforo_cobertura",
    "format_brl",
]
