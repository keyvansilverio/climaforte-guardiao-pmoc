"""SQLAlchemy 2.0 SQLite persistence layer for Guardião de Contratos PMOC."""

from __future__ import annotations

from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Engine,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    or_,
    select,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
    sessionmaker,
)

from app.config import settings


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class Contract(Base):
    """Active PMOC contract and extracted legal rules."""

    __tablename__ = "contracts"

    contrato_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    cliente_nome: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    cnpj: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    mensalidade_atual_rs: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    data_inicio: Mapped[str] = mapped_column(String(32), nullable=False)
    mes_aniversario_reajuste: Mapped[int] = mapped_column(Integer, nullable=False)
    indice_reajuste: Mapped[str] = mapped_column(String(32), nullable=False, default="IPCA")
    ano_ultimo_reajuste: Mapped[int] = mapped_column(Integer, nullable=False)
    renovacao_tacita: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    cobertura_pecas_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    franquia_corretivas_mes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    taxa_visita_excedente_rs: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    equipamentos_anexo_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )

    sla_horas_critico: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    sla_suspende_sem_aprovacao: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    tem_multa_financeira: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    descricao_multa: Mapped[str | None] = mapped_column(String(255), nullable=True)

    status_revisao: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDENTE_JURIDICO", index=True
    )
    citacoes_pdf_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    confianca_baixa_motivo: Mapped[str | None] = mapped_column(Text, nullable=True)
    observacoes_juridico: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_ipca_notificacao: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDENTE"
    )
    modo_extracao: Mapped[str] = mapped_column(String(32), nullable=False, default="seed")

    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=_utcnow, onupdate=_utcnow
    )

    work_orders: Mapped[list[WorkOrder]] = relationship(
        back_populates="contract", cascade="all, delete-orphan"
    )

    @property
    def id(self) -> str:
        """Alias for contrato_id."""
        return self.contrato_id


class WorkOrder(Base):
    """Auvo field work order (Ordem de Serviço) and audit classification."""

    __tablename__ = "work_orders"

    os_num: Mapped[str] = mapped_column(String(64), primary_key=True)
    contract_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("contracts.contrato_id"), nullable=False, index=True
    )
    cliente_nome: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    tipo_os_auvo: Mapped[str] = mapped_column(String(64), nullable=False, default="CORRETIVA")
    data_exec: Mapped[str] = mapped_column(String(32), nullable=False)
    data_chegada_fat: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tag_equipamento: Mapped[str | None] = mapped_column(String(128), nullable=True)
    descricao_tecnico: Mapped[str] = mapped_column(Text, nullable=False)

    peca_custo_est_rs: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    valor_faturado_extra_rs: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    faturavel_extra: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    valor_estimado_faturavel_rs: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0
    )
    motivo_resumido: Mapped[str | None] = mapped_column(Text, nullable=True)
    categoria_motivo: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    clausula_referencia: Mapped[str | None] = mapped_column(String(255), nullable=True)
    alertas_regra_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    texto_orcamento_whatsapp: Mapped[str | None] = mapped_column(Text, nullable=True)

    status_faturamento: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDENTE", index=True
    )
    auditado_em: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    contract: Mapped[Contract] = relationship(back_populates="work_orders")


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    """Create parent directory for file-backed SQLite URLs if it does not exist."""
    if not database_url.startswith("sqlite:///"):
        return
    raw_path = database_url.removeprefix("sqlite:///")
    if raw_path in ("", ":memory:") or raw_path.startswith("file:"):
        return
    db_file = Path(raw_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine for SQLite (or other SQLAlchemy URLs)."""
    url = database_url or settings.resolved_database_url
    _ensure_sqlite_parent_dir(url)
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args, future=True)


engine: Engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Initialize database tables if they do not exist."""
    eng = target_engine or engine
    _ensure_sqlite_parent_dir(str(eng.url))
    Base.metadata.create_all(bind=eng)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a managed SQLAlchemy Session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Clean query helpers shared across data-eng, backend-ai, and tests
# ---------------------------------------------------------------------------

CORRECTIVE_OS_TYPES = frozenset({"CORRETIVA", "EMERGENCIAL"})


def get_contract_by_id(db: Session, contract_id: str) -> Contract | None:
    """Fetch a single contract by its primary key (contrato_id)."""
    return db.get(Contract, contract_id)


def list_contracts(
    db: Session,
    q: str | None = None,
    status: str | None = None,
) -> list[Contract]:
    """List contracts with optional search (client name, CNPJ, ID) and status filter."""
    stmt = select(Contract)
    if status and status.strip() and status.upper() != "TODOS":
        stmt = stmt.where(Contract.status_revisao == status.strip().upper())
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Contract.cliente_nome.ilike(pattern),
                Contract.cnpj.ilike(pattern),
                Contract.contrato_id.ilike(pattern),
            )
        )
    stmt = stmt.order_by(Contract.contrato_id.asc())
    return list(db.scalars(stmt).all())


def get_work_order_by_num(db: Session, os_num: str) -> WorkOrder | None:
    """Fetch a single work order by its OS number."""
    return db.get(WorkOrder, os_num)


def list_work_orders(
    db: Session,
    only_billable: bool = False,
    status: str | None = None,
    q: str | None = None,
    contract_id: str | None = None,
) -> list[WorkOrder]:
    """List work orders with optional filters."""
    stmt = select(WorkOrder)
    if only_billable:
        stmt = stmt.where(WorkOrder.faturavel_extra.is_(True))
    if status and status.strip() and status.upper() != "TODOS":
        stmt = stmt.where(WorkOrder.status_faturamento == status.strip().upper())
    if contract_id:
        stmt = stmt.where(WorkOrder.contract_id == contract_id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                WorkOrder.os_num.ilike(pattern),
                WorkOrder.cliente_nome.ilike(pattern),
                WorkOrder.descricao_tecnico.ilike(pattern),
                WorkOrder.motivo_resumido.ilike(pattern),
                WorkOrder.tag_equipamento.ilike(pattern),
            )
        )
    stmt = stmt.order_by(WorkOrder.data_exec.desc(), WorkOrder.os_num.desc())
    return list(db.scalars(stmt).all())


def count_corrective_visits_in_month(
    db: Session,
    contract_id: str,
    year_month: str = "2026-12",
) -> int:
    """Count corrective/emergency visits for a contract within a YYYY-MM period."""
    stmt = select(WorkOrder).where(
        WorkOrder.contract_id == contract_id,
        WorkOrder.data_exec.like(f"{year_month}%"),
    )
    orders = db.scalars(stmt).all()
    return sum(1 for wo in orders if (wo.tipo_os_auvo or "").upper() in CORRECTIVE_OS_TYPES)


def get_corrective_visit_ordinal(
    db: Session,
    contract_id: str,
    os_num: str,
    year_month: str | None = None,
) -> int:
    """Return 1-based chronological ordinal of a corrective OS within its month (0 if non-corrective)."""
    target = get_work_order_by_num(db, os_num)
    if not target or (target.tipo_os_auvo or "").upper() not in CORRECTIVE_OS_TYPES:
        return 0
    ym = year_month or (target.data_exec[:7] if target.data_exec else "2026-12")
    stmt = (
        select(WorkOrder)
        .where(
            WorkOrder.contract_id == contract_id,
            WorkOrder.data_exec.like(f"{ym}%"),
        )
        .order_by(WorkOrder.data_exec.asc(), WorkOrder.os_num.asc())
    )
    corrective = [
        wo
        for wo in db.scalars(stmt).all()
        if (wo.tipo_os_auvo or "").upper() in CORRECTIVE_OS_TYPES
    ]
    for idx, wo in enumerate(corrective, start=1):
        if wo.os_num == os_num:
            return idx
    return len(corrective)
