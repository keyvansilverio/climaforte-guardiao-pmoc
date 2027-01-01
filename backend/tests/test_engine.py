"""Unit & integration tests for the hybrid audit engine, IPCA calculator, and LGPD PII scrubbing."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.config import REPO_ROOT
from app.database import (
    Contract,
    count_corrective_visits_in_month,
    create_db_engine,
    get_contract_by_id,
    get_work_order_by_num,
    init_db,
    list_contracts,
)
from app.seed_data import seed_database
from app.services.audit_engine import (
    audit_all_work_orders,
    audit_work_order,
    calculate_ipca_status,
    compute_semaforo_cobertura,
)
from app.services.pdf_extractor import (
    extract_contract_from_pdf,
    scrub_pii,
    scrub_pii_with_count,
)

CPF_REGEX = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
SAMPLE_PDF_DIR = REPO_ROOT / "data" / "samples" / "pdfs"


@pytest.fixture()
def seeded_db(tmp_path: Path) -> Session:
    """Provide an isolated SQLite session seeded with the ClimaForte portfolio."""
    db_file = tmp_path / "engine_test.db"
    eng = create_db_engine(f"sqlite:///{db_file}")
    init_db(eng)
    session_factory = sessionmaker(bind=eng, autocommit=False, autoflush=False, expire_on_commit=False)
    db = session_factory()
    try:
        seed_database(db)
        yield db
    finally:
        db.close()
        eng.dispose()


# ---------------------------------------------------------------------------
# 1. Deterministic Layer 1 Rules: Franchise, Annex Tags, IPCA
# ---------------------------------------------------------------------------


def test_deterministic_franchise_rule() -> None:
    contract = {
        "contrato_id": "PMOC-TEST-FRANQ",
        "cliente_nome": "SuperMix Teste",
        "franquia_corretivas_mes": 3,
        "taxa_visita_excedente_rs": 480.0,
        "cobertura_pecas": {
            "tipo": "DESGASTE_LEVE",
            "teto_peca_rs": 400.0,
            "gas_kg_ano_incluido": 1.0,
            "pecas_excluidas": ["compressor"],
            "dano_terceiro_excluido": True,
        },
        "equipamentos_anexo": [{"tag": "SPLIT-01", "tipo": "Split"}],
        "sla_suspende_sem_aprovacao": True,
    }
    wo = {
        "os_num": "OS-T01",
        "tipo_os_auvo": "CORRETIVA",
        "tag_equipamento": "SPLIT-01",
        "descricao_tecnico": "Ajuste de termostato e limpeza de dreno.",
        "peca_custo_est_rs": 0.0,
    }

    within_limit = audit_work_order(wo, contract, visitas_mes_atual=3)
    assert within_limit["faturavel_extra"] is False
    assert within_limit["valor_estimado_faturavel_rs"] == 0.0

    over_limit = audit_work_order(wo, contract, visitas_mes_atual=4)
    assert over_limit["faturavel_extra"] is True
    assert over_limit["categoria_motivo"] == "FRANQUIA_EXCEDIDA"
    assert over_limit["valor_estimado_faturavel_rs"] == 480.0
    assert any("FRANQUIA_EXCEDIDA" in alert for alert in over_limit["alertas_regra"])
    assert "OS-T01" in (over_limit["texto_orcamento_whatsapp"] or "")


def test_deterministic_annex_tag_rule() -> None:
    contract = {
        "contrato_id": "PMOC-TEST-ANEXO",
        "cliente_nome": "Clínica Vida Teste",
        "franquia_corretivas_mes": None,
        "taxa_visita_excedente_rs": 0.0,
        "cobertura_pecas": {
            "tipo": "COM_TETO",
            "teto_peca_rs": 1500.0,
            "gas_kg_ano_incluido": 2.0,
            "pecas_excluidas": ["compressor"],
            "dano_terceiro_excluido": True,
        },
        "equipamentos_anexo": [
            {"tag": "SPL-CV-01", "tipo": "Split"},
            {"tag": "SPL-CV-02", "tipo": "Split"},
        ],
    }

    covered_wo = {
        "os_num": "OS-ANX-1",
        "tipo_os_auvo": "CORRETIVA",
        "tag_equipamento": "SPL-CV-01",
        "descricao_tecnico": "Troca de motor ventilador por desgaste natural.",
        "peca_custo_est_rs": 1290.0,
    }
    res_ok = audit_work_order(covered_wo, contract, visitas_mes_atual=1)
    assert res_ok["faturavel_extra"] is False
    assert res_ok["valor_estimado_faturavel_rs"] == 0.0

    unlisted_wo = {
        "os_num": "OS-ANX-2",
        "tipo_os_auvo": "CORRETIVA",
        "tag_equipamento": "SPL-NOVO-99",
        "descricao_tecnico": "Troca de motor ventilador em equipamento novo na diretoria.",
        "peca_custo_est_rs": 1290.0,
    }
    res_out = audit_work_order(unlisted_wo, contract, visitas_mes_atual=2)
    assert res_out["faturavel_extra"] is True
    assert res_out["categoria_motivo"] == "FORA_DO_ANEXO"
    assert res_out["valor_estimado_faturavel_rs"] == pytest.approx(1741.50, abs=0.01)
    assert "Cláusula 3.2" in res_out["clausula_referencia"]
    assert any("FORA_DO_ANEXO" in alert for alert in res_out["alertas_regra"])


def test_ipca_calculation_one_and_two_overdue_cycles_and_upcoming() -> None:
    ref = date(2027, 1, 1)

    # 1 overdue cycle (5.1%)
    c_1cycle = {
        "mensalidade_atual_rs": 10000.0,
        "mes_aniversario_reajuste": 10,
        "ano_ultimo_reajuste": 2025,
    }
    r1 = calculate_ipca_status(c_1cycle, ref_date=ref, annual_rate=0.051)
    assert r1["status"] == "ATRASADO"
    assert r1["ipca_atrasado"] is True
    assert r1["ciclos_atrasados"] == 1
    assert r1["percentual_acumulado"] == pytest.approx(5.1, abs=0.01)
    assert r1["novo_valor_sugerido_rs"] == pytest.approx(10510.0, abs=0.01)
    assert r1["perda_mensal_rs"] == pytest.approx(510.0, abs=0.01)

    # 2 overdue cycles compounded ((1.051)^2 - 1 = 10.4601%)
    c_2cycles = {
        "mensalidade_atual_rs": 10000.0,
        "mes_aniversario_reajuste": 6,
        "ano_ultimo_reajuste": 2024,
    }
    r2 = calculate_ipca_status(c_2cycles, ref_date=ref, annual_rate=0.051)
    assert r2["status"] == "ATRASADO"
    assert r2["ciclos_atrasados"] == 2
    assert r2["percentual_acumulado"] == pytest.approx(10.46, abs=0.01)
    assert r2["novo_valor_sugerido_rs"] == pytest.approx(11046.01, abs=0.02)
    assert r2["perda_mensal_rs"] == pytest.approx(1046.01, abs=0.02)

    # Upcoming within 30 days (Jan/2027 anniversary, last adjusted in Jan/2026)
    c_upcoming = {
        "mensalidade_atual_rs": 8000.0,
        "mes_aniversario_reajuste": 1,
        "ano_ultimo_reajuste": 2026,
    }
    r_up = calculate_ipca_status(c_upcoming, ref_date=ref, annual_rate=0.051)
    assert r_up["status"] == "VENCE_30D"
    assert r_up["ipca_atrasado"] is False
    assert r_up["ciclos_atrasados"] == 0
    assert r_up["perda_mensal_rs"] == 0.0

    # Up-to-date (Mar/2026 adjusted -> next due Mar/2027)
    c_ok = {
        "mensalidade_atual_rs": 8000.0,
        "mes_aniversario_reajuste": 3,
        "ano_ultimo_reajuste": 2026,
    }
    r_ok = calculate_ipca_status(c_ok, ref_date=ref, annual_rate=0.051)
    assert r_ok["status"] == "EM_DIA"
    assert r_ok["ciclos_atrasados"] == 0
    assert r_ok["perda_mensal_rs"] == 0.0


def test_seeded_portfolio_ipca_exact_math(seeded_db: Session) -> None:
    contracts = list_contracts(seeded_db)
    assert len(contracts) == 36

    overdue = []
    upcoming = []
    for contract in contracts:
        info = calculate_ipca_status(contract, ref_date=date(2027, 1, 1), annual_rate=0.051)
        if info["status"] == "ATRASADO":
            overdue.append(info)
        elif info["status"] == "VENCE_30D":
            upcoming.append(info)

    assert len(overdue) == 24
    assert sum(1 for x in overdue if x["ciclos_atrasados"] == 1) == 15
    assert sum(1 for x in overdue if x["ciclos_atrasados"] == 2) == 9
    assert len(upcoming) >= 3

    total_ipca_loss = round(sum(x["perda_mensal_rs"] for x in overdue), 2)
    assert 16200.0 <= total_ipca_loss <= 16800.0


# ---------------------------------------------------------------------------
# 2. LGPD PII Scrubbing & PDF Extraction
# ---------------------------------------------------------------------------


def test_scrub_pii_masks_cpf_rg_bank_pix_but_keeps_cnpj() -> None:
    raw = (
        "CONTRATANTE: Clínica Exemplo Ltda, CNPJ: 12.345.678/0001-90. "
        "Representante Legal: João Silva, CPF: 345.678.901-22, RG: 44.555.666-7. "
        "Dados para reembolso: Banco Itaú (341), Agência: 0451, Conta Corrente: 98765-4, "
        "Chave PIX: financeiro@exemplo.com.br."
    )
    cleaned, count = scrub_pii_with_count(raw)
    assert count >= 5
    # CNPJ MUST be preserved
    assert "12.345.678/0001-90" in cleaned
    # Personal & banking PII MUST NOT leak
    assert "345.678.901-22" not in cleaned
    assert "44.555.666-7" not in cleaned
    assert "0451" not in cleaned
    assert "98765-4" not in cleaned
    assert "financeiro@exemplo.com.br" not in cleaned
    assert "[CPF_REMOVIDO]" in cleaned
    assert scrub_pii("Sem dados pessoais") == "Sem dados pessoais"


@pytest.mark.parametrize(
    "pdf_filename",
    [
        "contrato_rede_hoteis_paulista.pdf",
        "contrato_hospital_santa_clara.pdf",
    ],
)
def test_pdf_extraction_scrubs_all_pii_on_sample_pdfs(pdf_filename: str) -> None:
    pdf_path = SAMPLE_PDF_DIR / pdf_filename
    assert pdf_path.is_file(), f"Sample PDF missing: {pdf_path}"

    extracted = extract_contract_from_pdf(pdf_path.read_bytes(), pdf_filename)

    assert extracted["status_revisao"] == "PENDENTE_JURIDICO"
    assert extracted["pii_scrubbed_count"] > 0
    assert extracted["cliente_nome"]
    assert re.match(r"^\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}$", extracted["cnpj"])
    assert extracted["mensalidade_atual_rs"] > 0
    assert len(extracted["citacoes_pdf"]) >= 1

    # Guarantee zero CPF leaks anywhere in the serialized output
    serialized = json.dumps(extracted, ensure_ascii=False)
    assert CPF_REGEX.search(serialized) is None
    assert "Agência: 0" not in serialized
    assert "Conta Corrente: " not in serialized


def test_pdf_extraction_handles_scanned_or_invalid_pdf_gracefully() -> None:
    extracted = extract_contract_from_pdf(b"%PDF-1.4\n%%EOF\n", "contrato_escaneado_sem_ocr.pdf")
    assert extracted["status_revisao"] == "PENDENTE_JURIDICO"
    assert extracted["confianca_baixa_motivo"] is not None
    assert "escaneado" in extracted["confianca_baixa_motivo"].lower()


# ---------------------------------------------------------------------------
# 3. Hybrid Audit Engine across the 6 ClimaForte Core Clients & 10 Exact OS
# ---------------------------------------------------------------------------


def test_hybrid_audit_engine_on_all_six_climaforte_clients(seeded_db: Session) -> None:
    summary = audit_all_work_orders(seeded_db)
    assert summary.total_auditadas == 30
    assert summary.total_faturaveis_extra >= 18
    assert 65000.0 <= summary.valor_total_estimado_rs <= 70000.0

    # SuperMix Loja 03 must have 5 Dec/2026 corrective visits (> 3 franchise)
    assert count_corrective_visits_in_month(seeded_db, "PMOC-002", "2026-12") == 5

    # Verify all 10 exact work orders from Lucas's sample across the 6 core clients:
    # 1. MedPlus (PMOC-001)
    os_8412 = get_work_order_by_num(seeded_db, "OS-8412")
    assert os_8412 is not None
    assert os_8412.faturavel_extra is False
    assert os_8412.valor_estimado_faturavel_rs == 0.0

    os_8429 = get_work_order_by_num(seeded_db, "OS-8429")
    assert os_8429 is not None
    assert os_8429.faturavel_extra is True
    assert os_8429.categoria_motivo == "PECA_EXCLUIDA"
    assert os_8429.valor_estimado_faturavel_rs == pytest.approx(5251.50, abs=0.01)
    assert os_8429.texto_orcamento_whatsapp is not None
    assert "MedPlus" in os_8429.texto_orcamento_whatsapp

    # 2. SuperMix Supermercados - Loja 03 (PMOC-002)
    os_8441 = get_work_order_by_num(seeded_db, "OS-8441")
    assert os_8441 is not None
    assert os_8441.faturavel_extra is True
    assert os_8441.valor_estimado_faturavel_rs == pytest.approx(7317.00, abs=0.01)

    os_8455 = get_work_order_by_num(seeded_db, "OS-8455")
    assert os_8455 is not None
    assert os_8455.faturavel_extra is True
    assert any("FRANQUIA_EXCEDIDA" in a for a in os_8455.alertas_regra_json)
    assert os_8455.valor_estimado_faturavel_rs == pytest.approx(858.00, abs=0.01)

    os_8490 = get_work_order_by_num(seeded_db, "OS-8490")
    assert os_8490 is not None
    assert os_8490.faturavel_extra is True
    assert os_8490.categoria_motivo == "FRANQUIA_EXCEDIDA"
    assert os_8490.valor_estimado_faturavel_rs == pytest.approx(480.00, abs=0.01)

    # 3. Hotel Imperial (PMOC-003) — Cláusula 7.4 third-party damage
    os_8468 = get_work_order_by_num(seeded_db, "OS-8468")
    assert os_8468 is not None
    assert os_8468.faturavel_extra is True
    assert os_8468.categoria_motivo == "DANO_TERCEIRO"
    assert "7.4" in (os_8468.clausula_referencia or "")
    assert os_8468.valor_estimado_faturavel_rs == pytest.approx(2214.00, abs=0.01)

    # 4. Clínica Vida (PMOC-004) — Cláusula 3.2 out of Annex II
    os_8477 = get_work_order_by_num(seeded_db, "OS-8477")
    assert os_8477 is not None
    assert os_8477.faturavel_extra is True
    assert os_8477.categoria_motivo == "FORA_DO_ANEXO"
    assert "3.2" in (os_8477.clausula_referencia or "")
    assert os_8477.valor_estimado_faturavel_rs == pytest.approx(1741.50, abs=0.01)

    # 5. Condomínio Alpha Tower (PMOC-005)
    os_8503 = get_work_order_by_num(seeded_db, "OS-8503")
    assert os_8503 is not None
    assert os_8503.faturavel_extra is False
    assert os_8503.valor_estimado_faturavel_rs == 0.0

    os_8519 = get_work_order_by_num(seeded_db, "OS-8519")
    assert os_8519 is not None
    assert os_8519.faturavel_extra is True
    assert os_8519.valor_estimado_faturavel_rs == pytest.approx(3982.50, abs=0.01)

    # 6. Laboratório BioAnálise (PMOC-006) — Cláusula 6.3
    os_8531 = get_work_order_by_num(seeded_db, "OS-8531")
    assert os_8531 is not None
    assert os_8531.faturavel_extra is True
    assert "6.3" in (os_8531.clausula_referencia or "")
    assert os_8531.valor_estimado_faturavel_rs == pytest.approx(4293.00, abs=0.01)


def test_semaforo_cobertura_statuses(seeded_db: Session) -> None:
    medplus = get_contract_by_id(seeded_db, "PMOC-001")
    supermix = get_contract_by_id(seeded_db, "PMOC-002")
    alpha = get_contract_by_id(seeded_db, "PMOC-005")
    assert isinstance(medplus, Contract)
    assert isinstance(supermix, Contract)
    assert isinstance(alpha, Contract)

    # MedPlus approved with excluded parts -> AMARELO
    color_mp, _ = compute_semaforo_cobertura(medplus, visitas_mes_atual=1)
    assert color_mp == "AMARELO"

    # SuperMix with 5 visits (> 3 franchise) -> VERMELHO
    color_sm, reason_sm = compute_semaforo_cobertura(supermix, visitas_mes_atual=5)
    assert color_sm == "VERMELHO"
    assert "5/3" in reason_sm

    # Alpha Tower pending legal review -> VERMELHO
    color_at, reason_at = compute_semaforo_cobertura(alpha, visitas_mes_atual=1)
    assert color_at == "VERMELHO"
    assert "jurídico" in reason_at.lower()
