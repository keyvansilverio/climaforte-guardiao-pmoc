"""FastAPI entrypoint for Guardião de Contratos PMOC — ClimaForte."""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from fastapi import Body, Depends, FastAPI, File, HTTPException, Query, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import REPO_ROOT, settings
from app.database import (
    Contract,
    SessionLocal,
    WorkOrder,
    count_corrective_visits_in_month,
    get_contract_by_id,
    get_corrective_visit_ordinal,
    get_db,
    get_work_order_by_num,
    init_db,
    list_contracts,
    list_work_orders,
)
from app.schemas import (
    AuditRunResult,
    CitacaoPDF,
    CoberturaPecas,
    ContractExtractResponse,
    ContractOut,
    ContractUpdate,
    EquipamentoAnexo,
    ExecutiveDashboardOut,
    HealthOut,
    IpcaContractOut,
    LeakCategoryBreakdown,
    RecoveryProjectionPoint,
    WorkOrderCreate,
    WorkOrderOut,
    WorkOrderStatusUpdate,
)
from app.services.audit_engine import (
    apply_audit_to_work_order,
    audit_all_work_orders,
    build_contract_whatsapp_template,
    build_ipca_notification_text,
    calculate_ipca_status,
    compute_semaforo_cobertura,
)
from app.services.exporters import (
    generate_executive_report_csv,
    generate_executive_report_html,
    generate_offline_fallback_csv,
    generate_offline_fallback_xlsx,
)
from app.services.pdf_extractor import extract_contract_from_pdf

logger = logging.getLogger(__name__)

FRONTEND_DIST_DIR = REPO_ROOT / "frontend" / "dist"


def _bootstrap_database() -> None:
    """Initialize SQLite schema, seed ClimaForte dataset if empty, and run initial OS audit."""
    init_db()
    db = SessionLocal()
    try:
        contracts_count = db.scalar(select(func.count()).select_from(Contract)) or 0
        if contracts_count == 0:
            try:
                from app.seed_data import seed_database

                seed_database(db)
            except ImportError:
                logger.warning("app.seed_data not available yet; starting with empty database.")

        unaudited_count = (
            db.scalar(
                select(func.count()).select_from(WorkOrder).where(WorkOrder.auditado_em.is_(None))
            )
            or 0
        )
        if unaudited_count > 0:
            audit_all_work_orders(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    _bootstrap_database()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "MVP de governança e auditoria de contratos PMOC para a ClimaForte: "
        "extração jurídica de PDFs com mascaramento LGPD, consulta rápida com semáforo, "
        "auditoria híbrida de Ordens de Serviço (Auvo) e recuperação de reajustes IPCA."
    ),
    lifespan=lifespan,
)

cors_origins = settings.cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=cors_origins != ["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Serialization & Aggregation Helpers
# ---------------------------------------------------------------------------


def _contract_to_out(db: Session, contract: Contract) -> ContractOut:
    visitas = count_corrective_visits_in_month(db, contract.contrato_id)
    ipca = calculate_ipca_status(contract)
    semaforo, semaforo_motivo = compute_semaforo_cobertura(contract, visitas_mes_atual=visitas)
    wa_template = build_contract_whatsapp_template(contract, visitas_mes_atual=visitas)

    cobertura = CoberturaPecas.model_validate(contract.cobertura_pecas_json or {})
    equipamentos = [
        EquipamentoAnexo.model_validate(eq) for eq in (contract.equipamentos_anexo_json or [])
    ]
    citacoes = [CitacaoPDF.model_validate(cit) for cit in (contract.citacoes_pdf_json or [])]

    return ContractOut(
        id=contract.contrato_id,
        contrato_id=contract.contrato_id,
        cliente_nome=contract.cliente_nome,
        cnpj=contract.cnpj,
        mensalidade_atual_rs=contract.mensalidade_atual_rs,
        data_inicio=contract.data_inicio,
        mes_aniversario_reajuste=contract.mes_aniversario_reajuste,
        indice_reajuste=contract.indice_reajuste,
        ano_ultimo_reajuste=contract.ano_ultimo_reajuste,
        renovacao_tacita=contract.renovacao_tacita,
        cobertura_pecas=cobertura,
        franquia_corretivas_mes=contract.franquia_corretivas_mes,
        taxa_visita_excedente_rs=contract.taxa_visita_excedente_rs,
        equipamentos_anexo=equipamentos,
        sla_horas_critico=contract.sla_horas_critico,
        sla_suspende_sem_aprovacao=contract.sla_suspende_sem_aprovacao,
        tem_multa_financeira=contract.tem_multa_financeira,
        descricao_multa=contract.descricao_multa,
        status_revisao=contract.status_revisao,
        citacoes_pdf=citacoes,
        confianca_baixa_motivo=contract.confianca_baixa_motivo,
        observacoes_juridico=contract.observacoes_juridico,
        status_ipca_notificacao=contract.status_ipca_notificacao,
        modo_extracao=contract.modo_extracao,
        visitas_mes_atual=visitas,
        ipca_ciclos_atrasados=ipca["ciclos_atrasados"],
        ipca_percentual_acumulado=ipca["percentual_acumulado"],
        ipca_perda_mensal_rs=ipca["perda_mensal_rs"],
        ipca_novo_valor_rs=ipca["novo_valor_sugerido_rs"],
        ipca_atrasado=ipca["ipca_atrasado"],
        ipca_status=ipca["status"],
        semaforo_cobertura=semaforo,
        semaforo_motivo=semaforo_motivo,
        whatsapp_template_orcamento=wa_template,
        created_at=contract.created_at,
        updated_at=contract.updated_at,
    )


def _contract_to_ipca_out(contract: Contract) -> IpcaContractOut:
    ipca = calculate_ipca_status(contract)
    return IpcaContractOut(
        contrato_id=contract.contrato_id,
        cliente_nome=contract.cliente_nome,
        cnpj=contract.cnpj,
        mensalidade_atual_rs=contract.mensalidade_atual_rs,
        mes_aniversario_reajuste=contract.mes_aniversario_reajuste,
        indice_reajuste=contract.indice_reajuste,
        ano_ultimo_reajuste=contract.ano_ultimo_reajuste,
        ciclos_atrasados=ipca["ciclos_atrasados"],
        percentual_acumulado=ipca["percentual_acumulado"],
        novo_valor_sugerido_rs=ipca["novo_valor_sugerido_rs"],
        perda_mensal_rs=ipca["perda_mensal_rs"],
        status_ipca=ipca["status"],
        status_ipca_notificacao=contract.status_ipca_notificacao,
        status_revisao=contract.status_revisao,
        texto_notificacao_cliente=build_ipca_notification_text(contract, ipca),
    )


def _collect_ipca_items(
    db: Session, include_upcoming: bool = True
) -> list[IpcaContractOut]:
    contracts = list_contracts(db)
    items: list[IpcaContractOut] = []
    for contract in contracts:
        dto = _contract_to_ipca_out(contract)
        if dto.status_ipca == "ATRASADO" or (include_upcoming and dto.status_ipca == "VENCE_30D"):
            items.append(dto)
    items.sort(
        key=lambda x: (
            0 if x.status_ipca == "ATRASADO" else 1,
            -x.perda_mensal_rs,
            x.contrato_id,
        )
    )
    return items


def _build_executive_dashboard(db: Session) -> ExecutiveDashboardOut:
    contracts = list_contracts(db)
    work_orders = list_work_orders(db)

    total_contratos = len(contracts)
    aprovados_qtd = sum(1 for c in contracts if c.status_revisao == "APROVADO_JURIDICO")
    pendentes_qtd = total_contratos - aprovados_qtd
    aprovacao_pct = round((aprovados_qtd / total_contratos) * 100.0, 1) if total_contratos else 0.0

    ipca_atrasado_total = 0.0
    ipca_atrasados_qtd = 0
    ipca_vence_30d_qtd = 0
    for c in contracts:
        ipca = calculate_ipca_status(c)
        if ipca["status"] == "ATRASADO":
            ipca_atrasados_qtd += 1
            ipca_atrasado_total += float(ipca["perda_mensal_rs"])
        elif ipca["status"] == "VENCE_30D":
            ipca_vence_30d_qtd += 1

    ipca_atrasado_total = round(ipca_atrasado_total, 2)

    billable_orders = [wo for wo in work_orders if wo.faturavel_extra]
    pecas_servicos_total = round(
        sum(float(wo.valor_estimado_faturavel_rs or 0.0) for wo in billable_orders), 2
    )
    valor_ja_faturado = round(
        sum(float(wo.valor_faturado_extra_rs or 0.0) for wo in work_orders), 2
    )
    vazamento_total = round(pecas_servicos_total + ipca_atrasado_total, 2)

    rec_30d_pecas = round(pecas_servicos_total * 0.55, 2)
    rec_30d_ipca = round(ipca_atrasado_total * 0.60, 2)
    rec_30d = round(rec_30d_pecas + rec_30d_ipca, 2)

    rec_60d_pecas = round(pecas_servicos_total * 0.85, 2)
    rec_60d_ipca = round(ipca_atrasado_total * 0.90, 2)
    rec_60d = round(rec_60d_pecas + rec_60d_ipca, 2)

    category_labels = {
        "PECA_EXCLUIDA": "Peças Excluídas",
        "FRANQUIA_EXCEDIDA": "Franquia Excedida",
        "DANO_TERCEIRO": "Dano de Terceiro",
        "FORA_DO_ANEXO": "Fora do Anexo",
    }
    cat_totals: dict[str, dict[str, Any]] = {
        key: {"valor": 0.0, "qtd": 0} for key in category_labels
    }
    for wo in billable_orders:
        cat = wo.categoria_motivo or "PECA_EXCLUIDA"
        if cat not in cat_totals:
            cat_totals[cat] = {"valor": 0.0, "qtd": 0}
            category_labels[cat] = cat.replace("_", " ").title()
        cat_totals[cat]["valor"] += float(wo.valor_estimado_faturavel_rs or 0.0)
        cat_totals[cat]["qtd"] += 1

    breakdown: list[LeakCategoryBreakdown] = []
    for cat_key, stats in cat_totals.items():
        if stats["qtd"] > 0 or stats["valor"] > 0:
            breakdown.append(
                LeakCategoryBreakdown(
                    categoria=cat_key,
                    label_pt=category_labels[cat_key],
                    valor_mensal_rs=round(stats["valor"], 2),
                    quantidade=int(stats["qtd"]),
                )
            )
    if ipca_atrasados_qtd > 0 or ipca_atrasado_total > 0:
        breakdown.append(
            LeakCategoryBreakdown(
                categoria="REAJUSTE_IPCA",
                label_pt="Reajuste IPCA",
                valor_mensal_rs=ipca_atrasado_total,
                quantidade=ipca_atrasados_qtd,
            )
        )
    breakdown.sort(key=lambda item: -item.valor_mensal_rs)

    timeline = [
        RecoveryProjectionPoint(
            periodo="Hoje (Baseline)",
            vazamento_identificado_rs=vazamento_total,
            recuperacao_projetada_rs=valor_ja_faturado,
            pecas_servicos_rs=valor_ja_faturado,
            ipca_rs=0.0,
        ),
        RecoveryProjectionPoint(
            periodo="Meta 30 dias",
            vazamento_identificado_rs=vazamento_total,
            recuperacao_projetada_rs=rec_30d,
            pecas_servicos_rs=rec_30d_pecas,
            ipca_rs=rec_30d_ipca,
        ),
        RecoveryProjectionPoint(
            periodo="Meta 60 dias",
            vazamento_identificado_rs=vazamento_total,
            recuperacao_projetada_rs=rec_60d,
            pecas_servicos_rs=rec_60d_pecas,
            ipca_rs=rec_60d_ipca,
        ),
    ]

    modo_ia = "mock_local" if settings.USE_MOCK_LLM else "ia_conectada"
    modo_ia_label = (
        "Modo Local (Mock)" if settings.USE_MOCK_LLM else "IA Conectada (Claude ZDR)"
    )

    return ExecutiveDashboardOut(
        vazamento_mensal_total_rs=vazamento_total,
        pecas_servicos_fora_contrato_rs=pecas_servicos_total,
        ipca_atrasado_total_rs=ipca_atrasado_total,
        ipca_contratos_atrasados_qtd=ipca_atrasados_qtd,
        ipca_contratos_vence_30d_qtd=ipca_vence_30d_qtd,
        total_contratos=total_contratos,
        contratos_aprovados_qtd=aprovados_qtd,
        contratos_pendentes_qtd=pendentes_qtd,
        aprovacao_juridica_pct=aprovacao_pct,
        total_os_auditadas=len(work_orders),
        os_faturaveis_qtd=len(billable_orders),
        valor_ja_faturado_extra_rs=valor_ja_faturado,
        projecao_recuperacao_30d_rs=rec_30d,
        projecao_recuperacao_60d_rs=rec_60d,
        modo_ia=modo_ia,
        modo_ia_label=modo_ia_label,
        breakdown_categorias=breakdown,
        projecao_timeline=timeline,
        data_referencia=settings.REFERENCE_DATE,
    )


def _next_contract_id(db: Session) -> str:
    existing_ids = list(db.scalars(select(Contract.contrato_id)).all())
    max_num = 0
    for cid in existing_ids:
        m = re.search(r"(\d+)$", cid or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"PMOC-{max_num + 1:03d}"


def _next_os_num(db: Session) -> str:
    existing = list(db.scalars(select(WorkOrder.os_num)).all())
    max_num = 8999
    for num in existing:
        m = re.search(r"(\d+)$", num or "")
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"OS-{max_num + 1}"


# ---------------------------------------------------------------------------
# Health & Executive Dashboard Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/health", response_model=HealthOut, tags=["Sistema"])
def get_health(db: Session = Depends(get_db)) -> HealthOut:
    contracts_count = db.scalar(select(func.count()).select_from(Contract)) or 0
    work_orders_count = db.scalar(select(func.count()).select_from(WorkOrder)) or 0
    return HealthOut(
        status="ok",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        modo_ia="mock_local" if settings.USE_MOCK_LLM else "ia_conectada",
        zero_data_retention=settings.ZERO_DATA_RETENTION,
        database_ok=True,
        contracts_count=int(contracts_count),
        work_orders_count=int(work_orders_count),
    )


@app.get(
    "/api/dashboard/executive",
    response_model=ExecutiveDashboardOut,
    tags=["Visão Executiva"],
)
def get_executive_dashboard(db: Session = Depends(get_db)) -> ExecutiveDashboardOut:
    return _build_executive_dashboard(db)


# ---------------------------------------------------------------------------
# Contracts, Legal Approval & PDF Extraction Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/contracts", response_model=list[ContractOut], tags=["Contratos"])
def api_list_contracts(
    q: str | None = Query(default=None, description="Busca por cliente, CNPJ ou ID"),
    status_filter: str | None = Query(
        default=None, alias="status", description="PENDENTE_JURIDICO | APROVADO_JURIDICO"
    ),
    db: Session = Depends(get_db),
) -> list[ContractOut]:
    contracts = list_contracts(db, q=q, status=status_filter)
    return [_contract_to_out(db, c) for c in contracts]


@app.get("/api/contracts/{contract_id}", response_model=ContractOut, tags=["Contratos"])
def api_get_contract(contract_id: str, db: Session = Depends(get_db)) -> ContractOut:
    contract = get_contract_by_id(db, contract_id)
    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contrato '{contract_id}' não encontrado.",
        )
    return _contract_to_out(db, contract)


@app.patch("/api/contracts/{contract_id}", response_model=ContractOut, tags=["Contratos"])
def api_update_contract(
    contract_id: str,
    payload: ContractUpdate,
    db: Session = Depends(get_db),
) -> ContractOut:
    contract = get_contract_by_id(db, contract_id)
    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contrato '{contract_id}' não encontrado.",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "cobertura_pecas" in updates and updates["cobertura_pecas"] is not None:
        contract.cobertura_pecas_json = updates.pop("cobertura_pecas")
    if "equipamentos_anexo" in updates and updates["equipamentos_anexo"] is not None:
        contract.equipamentos_anexo_json = updates.pop("equipamentos_anexo")
    if "citacoes_pdf" in updates and updates["citacoes_pdf"] is not None:
        contract.citacoes_pdf_json = updates.pop("citacoes_pdf")

    for field, value in updates.items():
        if hasattr(contract, field):
            setattr(contract, field, value)

    contract.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(contract)
    return _contract_to_out(db, contract)


@app.post("/api/contracts/{contract_id}/approve", response_model=ContractOut, tags=["Contratos"])
def api_approve_contract(
    contract_id: str,
    body: dict[str, Any] | None = Body(default=None),
    db: Session = Depends(get_db),
) -> ContractOut:
    contract = get_contract_by_id(db, contract_id)
    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contrato '{contract_id}' não encontrado.",
        )
    contract.status_revisao = "APROVADO_JURIDICO"
    if body and body.get("observacoes_juridico"):
        contract.observacoes_juridico = str(body["observacoes_juridico"])
    contract.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(contract)
    return _contract_to_out(db, contract)


@app.post(
    "/api/contracts/extract-pdf",
    response_model=ContractExtractResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Contratos"],
)
async def api_extract_contract_pdf(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ContractExtractResponse:
    pdf_bytes = await file.read()
    if not pdf_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Arquivo PDF vazio.",
        )

    filename = file.filename or "contrato_upload.pdf"
    extracted = extract_contract_from_pdf(pdf_bytes, filename)
    new_id = _next_contract_id(db)

    contract = Contract(
        contrato_id=new_id,
        cliente_nome=extracted["cliente_nome"],
        cnpj=extracted["cnpj"],
        mensalidade_atual_rs=float(extracted["mensalidade_atual_rs"]),
        data_inicio=extracted["data_inicio"],
        mes_aniversario_reajuste=int(extracted["mes_aniversario_reajuste"]),
        indice_reajuste=extracted["indice_reajuste"],
        ano_ultimo_reajuste=int(extracted["ano_ultimo_reajuste"]),
        renovacao_tacita=bool(extracted.get("renovacao_tacita", True)),
        cobertura_pecas_json=extracted.get("cobertura_pecas", {}),
        franquia_corretivas_mes=extracted.get("franquia_corretivas_mes"),
        taxa_visita_excedente_rs=float(extracted.get("taxa_visita_excedente_rs", 0.0)),
        equipamentos_anexo_json=extracted.get("equipamentos_anexo", []),
        sla_horas_critico=int(extracted.get("sla_horas_critico", 24)),
        sla_suspende_sem_aprovacao=bool(extracted.get("sla_suspende_sem_aprovacao", True)),
        tem_multa_financeira=bool(extracted.get("tem_multa_financeira", False)),
        descricao_multa=extracted.get("descricao_multa"),
        status_revisao="PENDENTE_JURIDICO",
        citacoes_pdf_json=extracted.get("citacoes_pdf", []),
        confianca_baixa_motivo=extracted.get("confianca_baixa_motivo"),
        observacoes_juridico=extracted.get("observacoes_juridico"),
        status_ipca_notificacao="PENDENTE",
        modo_extracao=extracted.get("modo_extracao", "mock_local"),
    )
    db.add(contract)
    db.commit()
    db.refresh(contract)

    return ContractExtractResponse(
        contract=_contract_to_out(db, contract),
        pii_scrubbed_count=int(extracted.get("pii_scrubbed_count", 0)),
        pii_notice=str(extracted.get("pii_notice", "")),
        modo_extracao=str(extracted.get("modo_extracao", "mock_local")),
    )


# ---------------------------------------------------------------------------
# Instant Lookup for Atendimento (Vanessa)
# ---------------------------------------------------------------------------


@app.get("/api/lookup", response_model=list[ContractOut], tags=["Consulta Rápida"])
def api_lookup_contracts(
    q: str | None = Query(default=None, description="Busca rápida por nome do cliente ou CNPJ"),
    db: Session = Depends(get_db),
) -> list[ContractOut]:
    contracts = list_contracts(db, q=q)
    return [_contract_to_out(db, c) for c in contracts]


# ---------------------------------------------------------------------------
# Work Orders (Auvo) & Hybrid Audit Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/work-orders", response_model=list[WorkOrderOut], tags=["Ordens de Serviço"])
def api_list_work_orders(
    only_billable: bool = Query(default=False),
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    contract_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[WorkOrderOut]:
    orders = list_work_orders(
        db,
        only_billable=only_billable,
        status=status_filter,
        q=q,
        contract_id=contract_id,
    )
    return [WorkOrderOut.from_orm_model(wo) for wo in orders]


@app.post(
    "/api/work-orders",
    response_model=WorkOrderOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Ordens de Serviço"],
)
def api_create_work_order(
    payload: WorkOrderCreate,
    db: Session = Depends(get_db),
) -> WorkOrderOut:
    contract = get_contract_by_id(db, payload.contract_id)
    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contrato '{payload.contract_id}' não encontrado.",
        )

    os_num = (payload.os_num or "").strip() or _next_os_num(db)
    if get_work_order_by_num(db, os_num):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ordem de serviço '{os_num}' já existe.",
        )

    wo = WorkOrder(
        os_num=os_num,
        contract_id=contract.contrato_id,
        cliente_nome=payload.cliente_nome or contract.cliente_nome,
        tipo_os_auvo=(payload.tipo_os_auvo or "CORRETIVA").upper(),
        data_exec=payload.data_exec,
        data_chegada_fat=payload.data_chegada_fat,
        tag_equipamento=payload.tag_equipamento,
        descricao_tecnico=payload.descricao_tecnico,
        peca_custo_est_rs=payload.peca_custo_est_rs,
        valor_faturado_extra_rs=payload.valor_faturado_extra_rs,
        status_faturamento="PENDENTE",
    )
    db.add(wo)
    db.flush()

    ordinal = get_corrective_visit_ordinal(db, contract.contrato_id, wo.os_num)
    apply_audit_to_work_order(wo, contract, visitas_mes_atual=ordinal)
    db.commit()
    db.refresh(wo)
    return WorkOrderOut.from_orm_model(wo)


@app.post("/api/work-orders/audit", response_model=AuditRunResult, tags=["Ordens de Serviço"])
def api_audit_work_orders(db: Session = Depends(get_db)) -> AuditRunResult:
    return audit_all_work_orders(db)


@app.patch(
    "/api/work-orders/{os_num}/status",
    response_model=WorkOrderOut,
    tags=["Ordens de Serviço"],
)
def api_update_work_order_status(
    os_num: str,
    payload: WorkOrderStatusUpdate,
    db: Session = Depends(get_db),
) -> WorkOrderOut:
    wo = get_work_order_by_num(db, os_num)
    if not wo:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ordem de serviço '{os_num}' não encontrada.",
        )
    wo.status_faturamento = payload.status_faturamento
    if payload.valor_faturado_extra_rs is not None:
        wo.valor_faturado_extra_rs = payload.valor_faturado_extra_rs
    elif payload.status_faturamento == "FATURADO" and wo.valor_faturado_extra_rs == 0.0:
        wo.valor_faturado_extra_rs = wo.valor_estimado_faturavel_rs

    db.commit()
    db.refresh(wo)
    return WorkOrderOut.from_orm_model(wo)


# ---------------------------------------------------------------------------
# IPCA Overdue & Notification Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/ipca/overdue", response_model=list[IpcaContractOut], tags=["Reajustes IPCA"])
def api_list_ipca_overdue(
    include_upcoming: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[IpcaContractOut]:
    return _collect_ipca_items(db, include_upcoming=include_upcoming)


@app.post(
    "/api/ipca/{contract_id}/mark-notified",
    response_model=IpcaContractOut,
    tags=["Reajustes IPCA"],
)
def api_mark_ipca_notified(
    contract_id: str,
    db: Session = Depends(get_db),
) -> IpcaContractOut:
    contract = get_contract_by_id(db, contract_id)
    if not contract:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Contrato '{contract_id}' não encontrado.",
        )
    contract.status_ipca_notificacao = "NOTIFICADO"
    contract.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(contract)
    return _contract_to_ipca_out(contract)


# ---------------------------------------------------------------------------
# Exports (Executive HTML/CSV + Offline Fallback CSV/XLSX)
# ---------------------------------------------------------------------------


@app.get("/api/exports/executive-report.html", tags=["Exportações"])
def api_export_executive_html(db: Session = Depends(get_db)) -> HTMLResponse:
    dashboard = _build_executive_dashboard(db)
    contracts = [_contract_to_out(db, c) for c in list_contracts(db)]
    billable_os = [
        WorkOrderOut.from_orm_model(wo) for wo in list_work_orders(db, only_billable=True)
    ]
    overdue_ipca = _collect_ipca_items(db, include_upcoming=True)
    html_content = generate_executive_report_html(dashboard, contracts, billable_os, overdue_ipca)
    return HTMLResponse(
        content=html_content,
        headers={
            "Content-Disposition": 'inline; filename="Relatorio_Executivo_ClimaForte.html"'
        },
    )


@app.get("/api/exports/executive-report.csv", tags=["Exportações"])
def api_export_executive_csv(db: Session = Depends(get_db)) -> Response:
    billable_os = [
        WorkOrderOut.from_orm_model(wo) for wo in list_work_orders(db, only_billable=True)
    ]
    overdue_ipca = _collect_ipca_items(db, include_upcoming=False)
    csv_bytes = generate_executive_report_csv(billable_os, overdue_ipca)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="Relatorio_Executivo_ClimaForte.csv"'
        },
    )


@app.get("/api/exports/offline-fallback.csv", tags=["Exportações"])
def api_export_offline_csv(db: Session = Depends(get_db)) -> Response:
    contracts = [_contract_to_out(db, c) for c in list_contracts(db)]
    csv_bytes = generate_offline_fallback_csv(contracts)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="Resumo_Cobertura_Aprovado.csv"'
        },
    )


@app.get("/api/exports/offline-fallback.xlsx", tags=["Exportações"])
def api_export_offline_xlsx(db: Session = Depends(get_db)) -> Response:
    contracts = [_contract_to_out(db, c) for c in list_contracts(db)]
    billable_os = [
        WorkOrderOut.from_orm_model(wo) for wo in list_work_orders(db, only_billable=True)
    ]
    overdue_ipca = _collect_ipca_items(db, include_upcoming=True)
    xlsx_bytes = generate_offline_fallback_xlsx(contracts, billable_os, overdue_ipca)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="Resumo_Cobertura_Aprovado.xlsx"'
        },
    )


# ---------------------------------------------------------------------------
# Built Frontend SPA Serving (Single-Container Production / Docker Mode)
# ---------------------------------------------------------------------------

if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")),
        name="frontend-assets",
    )


@app.get("/{full_path:path}", include_in_schema=False)
def serve_spa_catchall(full_path: str) -> Response:
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Endpoint não encontrado.")

    if FRONTEND_DIST_DIR.is_dir():
        dist_root = FRONTEND_DIST_DIR.resolve()
        if full_path:
            candidate = (dist_root / full_path).resolve()
            if candidate.is_file() and str(candidate).startswith(str(dist_root)):
                return FileResponse(str(candidate))
        index_file = dist_root / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))

    return JSONResponse(
        {
            "app": settings.APP_NAME,
            "status": "api_running",
            "docs": "/docs",
            "health": "/api/health",
            "note": "Frontend SPA não compilado em frontend/dist (use Vite em dev ou npm run build).",
        }
    )
