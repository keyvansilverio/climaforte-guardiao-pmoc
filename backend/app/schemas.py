"""Canonical Pydantic v2 schemas for Guardião de Contratos PMOC REST API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CoberturaPecas(BaseModel):
    """Structured parts coverage policy extracted from a PMOC contract."""

    # Canonical values: SEM_PECAS | DESGASTE_LEVE | COM_TETO | INTEGRAL_COM_EXCLUSOES
    tipo: str = "DESGASTE_LEVE"
    teto_peca_rs: float | None = None
    gas_kg_ano_incluido: float = 0.0
    pecas_excluidas: list[str] = Field(default_factory=list)
    dano_terceiro_excluido: bool = True
    clausula_dano_terceiro: str | None = None
    clausula_pecas: str | None = None
    resumo_texto: str = ""


class EquipamentoAnexo(BaseModel):
    """Equipment item registered in the contract's PMOC Annex."""

    tag: str
    tipo: str
    modelo: str = ""
    local: str = ""
    capacidade_btu_tr: str | None = None
    anexo: str = "Anexo I"


class CitacaoPDF(BaseModel):
    """Verifiable source citation pointing back to a page and clause in the contract PDF."""

    campo: str
    pagina: int = 1
    clausula: str = ""
    trecho: str = ""


class ContractBase(BaseModel):
    """Core contract attributes shared across inputs and outputs."""

    contrato_id: str
    cliente_nome: str
    cnpj: str
    mensalidade_atual_rs: float = Field(ge=0.0)
    data_inicio: str
    mes_aniversario_reajuste: int = Field(ge=1, le=12)
    indice_reajuste: str = "IPCA"
    ano_ultimo_reajuste: int
    renovacao_tacita: bool = True

    cobertura_pecas: CoberturaPecas = Field(default_factory=CoberturaPecas)
    franquia_corretivas_mes: int | None = None
    taxa_visita_excedente_rs: float = Field(default=0.0, ge=0.0)
    equipamentos_anexo: list[EquipamentoAnexo] = Field(default_factory=list)

    sla_horas_critico: int = Field(default=24, ge=1)
    sla_suspende_sem_aprovacao: bool = True
    tem_multa_financeira: bool = False
    descricao_multa: str | None = None

    status_revisao: str = "PENDENTE_JURIDICO"
    citacoes_pdf: list[CitacaoPDF] = Field(default_factory=list)
    confianca_baixa_motivo: str | None = None
    observacoes_juridico: str | None = None
    status_ipca_notificacao: str = "PENDENTE"
    modo_extracao: str = "seed"


class ContractOut(ContractBase):
    """Contract response payload enriched with deterministic computed fields."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    visitas_mes_atual: int = 0
    ipca_ciclos_atrasados: int = 0
    ipca_percentual_acumulado: float = 0.0
    ipca_perda_mensal_rs: float = 0.0
    ipca_novo_valor_rs: float = 0.0
    ipca_atrasado: bool = False
    ipca_status: Literal["ATRASADO", "VENCE_30D", "EM_DIA"] = "EM_DIA"
    semaforo_cobertura: Literal["VERDE", "AMARELO", "VERMELHO"] = "AMARELO"
    semaforo_motivo: str = ""
    whatsapp_template_orcamento: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ContractUpdate(BaseModel):
    """Partial update payload used by Dra. Helena (Jurídico) to adjust extracted rules."""

    cliente_nome: str | None = None
    cnpj: str | None = None
    mensalidade_atual_rs: float | None = Field(default=None, ge=0.0)
    mes_aniversario_reajuste: int | None = Field(default=None, ge=1, le=12)
    indice_reajuste: str | None = None
    ano_ultimo_reajuste: int | None = None
    renovacao_tacita: bool | None = None

    cobertura_pecas: CoberturaPecas | None = None
    franquia_corretivas_mes: int | None = None
    taxa_visita_excedente_rs: float | None = Field(default=None, ge=0.0)
    equipamentos_anexo: list[EquipamentoAnexo] | None = None

    sla_horas_critico: int | None = Field(default=None, ge=1)
    sla_suspende_sem_aprovacao: bool | None = None
    tem_multa_financeira: bool | None = None
    descricao_multa: str | None = None

    status_revisao: str | None = None
    citacoes_pdf: list[CitacaoPDF] | None = None
    confianca_baixa_motivo: str | None = None
    observacoes_juridico: str | None = None
    status_ipca_notificacao: str | None = None


class ContractExtractResponse(BaseModel):
    """Response returned after uploading and extracting a contract PDF."""

    contract: ContractOut
    pii_scrubbed_count: int = 0
    pii_notice: str = ""
    modo_extracao: str = "mock_local"


class WorkOrderCreate(BaseModel):
    """Payload to register and immediately audit a new Auvo work order."""

    os_num: str | None = None
    contract_id: str
    cliente_nome: str | None = None
    tipo_os_auvo: str = "CORRETIVA"
    data_exec: str = "2026-12-28"
    data_chegada_fat: str | None = None
    tag_equipamento: str | None = None
    descricao_tecnico: str
    peca_custo_est_rs: float = Field(default=0.0, ge=0.0)
    valor_faturado_extra_rs: float = Field(default=0.0, ge=0.0)


class WorkOrderOut(BaseModel):
    """Audited work order returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    os_num: str
    contract_id: str
    cliente_nome: str
    tipo_os_auvo: str
    data_exec: str
    data_chegada_fat: str | None = None
    tag_equipamento: str | None = None
    descricao_tecnico: str
    peca_custo_est_rs: float
    valor_faturado_extra_rs: float
    faturavel_extra: bool
    valor_estimado_faturavel_rs: float
    motivo_resumido: str | None = None
    categoria_motivo: str | None = None
    clausula_referencia: str | None = None
    alertas_regra: list[str] = Field(default_factory=list)
    texto_orcamento_whatsapp: str | None = None
    status_faturamento: str
    auditado_em: datetime | None = None

    @classmethod
    def from_orm_model(cls, wo: Any) -> WorkOrderOut:
        """Convert a SQLAlchemy WorkOrder instance cleanly into WorkOrderOut."""
        return cls(
            os_num=wo.os_num,
            contract_id=wo.contract_id,
            cliente_nome=wo.cliente_nome,
            tipo_os_auvo=wo.tipo_os_auvo,
            data_exec=wo.data_exec,
            data_chegada_fat=wo.data_chegada_fat,
            tag_equipamento=wo.tag_equipamento,
            descricao_tecnico=wo.descricao_tecnico,
            peca_custo_est_rs=wo.peca_custo_est_rs,
            valor_faturado_extra_rs=wo.valor_faturado_extra_rs,
            faturavel_extra=wo.faturavel_extra,
            valor_estimado_faturavel_rs=wo.valor_estimado_faturavel_rs,
            motivo_resumido=wo.motivo_resumido,
            categoria_motivo=wo.categoria_motivo,
            clausula_referencia=wo.clausula_referencia,
            alertas_regra=list(wo.alertas_regra_json or []),
            texto_orcamento_whatsapp=wo.texto_orcamento_whatsapp,
            status_faturamento=wo.status_faturamento,
            auditado_em=wo.auditado_em,
        )


class WorkOrderStatusUpdate(BaseModel):
    """Status transition payload for Financeiro (Lucas & Cláudia)."""

    status_faturamento: Literal[
        "PENDENTE",
        "ORCAMENTO_ENVIADO",
        "APROVADO_CLIENTE",
        "FATURADO",
        "NAO_FATURAVEL",
    ]
    valor_faturado_extra_rs: float | None = Field(default=None, ge=0.0)


class AuditRunResult(BaseModel):
    """Summary returned when running a batch audit over work orders."""

    total_auditadas: int
    total_faturaveis_extra: int
    valor_total_estimado_rs: float
    modo_auditoria: Literal["mock_local", "ia_conectada"]
    auditado_em: datetime


class IpcaContractOut(BaseModel):
    """Overdue or upcoming IPCA contract readjustment record."""

    contrato_id: str
    cliente_nome: str
    cnpj: str
    mensalidade_atual_rs: float
    mes_aniversario_reajuste: int
    indice_reajuste: str
    ano_ultimo_reajuste: int
    ciclos_atrasados: int
    percentual_acumulado: float
    novo_valor_sugerido_rs: float
    perda_mensal_rs: float
    status_ipca: Literal["ATRASADO", "VENCE_30D", "EM_DIA"]
    status_ipca_notificacao: str
    status_revisao: str
    texto_notificacao_cliente: str = ""


class LeakCategoryBreakdown(BaseModel):
    """Monthly revenue leakage grouped by root-cause category."""

    categoria: str
    label_pt: str
    valor_mensal_rs: float
    quantidade: int


class RecoveryProjectionPoint(BaseModel):
    """Data point for the baseline / 30d / 60d cash recovery chart."""

    periodo: str
    vazamento_identificado_rs: float
    recuperacao_projetada_rs: float
    pecas_servicos_rs: float
    ipca_rs: float


class ExecutiveDashboardOut(BaseModel):
    """Executive KPIs and charts for Beto (CEO)."""

    vazamento_mensal_total_rs: float
    pecas_servicos_fora_contrato_rs: float
    ipca_atrasado_total_rs: float
    ipca_contratos_atrasados_qtd: int
    ipca_contratos_vence_30d_qtd: int
    total_contratos: int
    contratos_aprovados_qtd: int
    contratos_pendentes_qtd: int
    aprovacao_juridica_pct: float
    total_os_auditadas: int
    os_faturaveis_qtd: int
    valor_ja_faturado_extra_rs: float
    projecao_recuperacao_30d_rs: float
    projecao_recuperacao_60d_rs: float
    modo_ia: Literal["mock_local", "ia_conectada"]
    modo_ia_label: str
    breakdown_categorias: list[LeakCategoryBreakdown]
    projecao_timeline: list[RecoveryProjectionPoint]
    data_referencia: str


class HealthOut(BaseModel):
    """Service healthcheck payload."""

    status: str = "ok"
    app_name: str
    version: str
    modo_ia: Literal["mock_local", "ia_conectada"]
    zero_data_retention: bool
    database_ok: bool
    contracts_count: int
    work_orders_count: int
