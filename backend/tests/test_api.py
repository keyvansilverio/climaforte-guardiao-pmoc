"""End-to-end API tests for all Guardião de Contratos PMOC FastAPI endpoints."""

from __future__ import annotations

import io
import json
import re
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session, sessionmaker

import app.main as main_module
from app.config import REPO_ROOT
from app.database import create_db_engine, get_db, init_db
from app.seed_data import seed_database
from app.services.audit_engine import audit_all_work_orders

SAMPLE_PDF_PATH = REPO_ROOT / "data" / "samples" / "pdfs" / "contrato_rede_hoteis_paulista.pdf"
CPF_REGEX = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Create a FastAPI TestClient wired to a fresh, isolated temporary SQLite database."""
    db_file = tmp_path / "api_test.db"
    test_engine = create_db_engine(f"sqlite:///{db_file}")
    test_session_local = sessionmaker(
        bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False
    )

    init_db(test_engine)
    db = test_session_local()
    try:
        seed_database(db)
        audit_all_work_orders(db)
    finally:
        db.close()

    def override_get_db() -> Generator[Session, None, None]:
        session = test_session_local()
        try:
            yield session
        finally:
            session.close()

    # Ensure lifespan never touches the repo's persistent database during tests
    monkeypatch.setattr(main_module, "_bootstrap_database", lambda: None)
    main_module.app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(main_module.app) as test_client:
            yield test_client
    finally:
        main_module.app.dependency_overrides.clear()
        test_engine.dispose()


def test_health_and_executive_dashboard(client: TestClient) -> None:
    resp_health = client.get("/api/health")
    assert resp_health.status_code == 200
    health = resp_health.json()
    assert health["status"] == "ok"
    assert health["database_ok"] is True
    assert health["zero_data_retention"] is True
    assert health["contracts_count"] == 36
    assert health["work_orders_count"] == 30

    resp_dash = client.get("/api/dashboard/executive")
    assert resp_dash.status_code == 200
    dash = resp_dash.json()
    assert dash["total_contratos"] == 36
    assert dash["ipca_contratos_atrasados_qtd"] == 24
    assert 16200.0 <= dash["ipca_atrasado_total_rs"] <= 16800.0
    assert 65000.0 <= dash["pecas_servicos_fora_contrato_rs"] <= 70000.0
    assert 82000.0 <= dash["vazamento_mensal_total_rs"] <= 86000.0
    assert dash["projecao_recuperacao_60d_rs"] > dash["projecao_recuperacao_30d_rs"] > 0
    assert len(dash["breakdown_categorias"]) >= 4
    assert len(dash["projecao_timeline"]) == 3


def test_contracts_list_detail_lookup_patch_and_approve(client: TestClient) -> None:
    # List pending legal contracts
    resp_pending = client.get("/api/contracts", params={"status": "PENDENTE_JURIDICO"})
    assert resp_pending.status_code == 200
    pending_list = resp_pending.json()
    assert len(pending_list) == 10
    assert any(c["contrato_id"] == "PMOC-005" for c in pending_list)

    # Detail + 404
    resp_detail = client.get("/api/contracts/PMOC-001")
    assert resp_detail.status_code == 200
    assert resp_detail.json()["cliente_nome"] == "Rede Clínicas MedPlus"
    assert client.get("/api/contracts/PMOC-999").status_code == 404

    # Instant lookup by client name (SuperMix Loja 03)
    resp_lookup = client.get("/api/lookup", params={"q": "SuperMix"})
    assert resp_lookup.status_code == 200
    hits = resp_lookup.json()
    assert len(hits) >= 1
    supermix = next(c for c in hits if c["contrato_id"] == "PMOC-002")
    assert supermix["visitas_mes_atual"] == 5
    assert supermix["franquia_corretivas_mes"] == 3
    assert supermix["semaforo_cobertura"] == "VERMELHO"
    assert supermix["whatsapp_template_orcamento"]

    # Instant lookup by CNPJ (MedPlus)
    resp_cnpj = client.get("/api/lookup", params={"q": "12.345.678/0001-90"})
    assert resp_cnpj.status_code == 200
    assert resp_cnpj.json()[0]["contrato_id"] == "PMOC-001"

    # Patch rules on Alpha Tower (PMOC-005)
    resp_patch = client.patch(
        "/api/contracts/PMOC-005",
        json={
            "franquia_corretivas_mes": 5,
            "observacoes_juridico": "Franquia ajustada pela Dra. Helena conforme Aditivo 01.",
        },
    )
    assert resp_patch.status_code == 200
    patched = resp_patch.json()
    assert patched["franquia_corretivas_mes"] == 5
    assert "Aditivo 01" in patched["observacoes_juridico"]

    # Approve Alpha Tower (PMOC-005)
    before_pct = client.get("/api/dashboard/executive").json()["aprovacao_juridica_pct"]
    resp_approve = client.post(
        "/api/contracts/PMOC-005/approve",
        json={"observacoes_juridico": "Validado pela Dra. Helena."},
    )
    assert resp_approve.status_code == 200
    approved = resp_approve.json()
    assert approved["status_revisao"] == "APROVADO_JURIDICO"
    after_pct = client.get("/api/dashboard/executive").json()["aprovacao_juridica_pct"]
    assert after_pct > before_pct


def test_extract_pdf_endpoint_with_real_sample_pdf(client: TestClient) -> None:
    assert SAMPLE_PDF_PATH.is_file()

    # Empty upload rejected
    resp_empty = client.post(
        "/api/contracts/extract-pdf",
        files={"file": ("vazio.pdf", b"", "application/pdf")},
    )
    assert resp_empty.status_code == 400

    # Real sample PDF upload
    resp = client.post(
        "/api/contracts/extract-pdf",
        files={
            "file": (
                SAMPLE_PDF_PATH.name,
                SAMPLE_PDF_PATH.read_bytes(),
                "application/pdf",
            )
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["pii_scrubbed_count"] > 0
    assert "LGPD" in body["pii_notice"]
    assert body["contract"]["status_revisao"] == "PENDENTE_JURIDICO"
    assert len(body["contract"]["citacoes_pdf"]) >= 1

    # Confirm zero CPF leaked in API response
    assert CPF_REGEX.search(json.dumps(body, ensure_ascii=False)) is None

    # Confirm persisted in DB
    new_id = body["contract"]["contrato_id"]
    resp_get = client.get(f"/api/contracts/{new_id}")
    assert resp_get.status_code == 200
    assert resp_get.json()["contrato_id"] == new_id


def test_work_orders_create_audit_and_status_transitions(client: TestClient) -> None:
    # Filter billable work orders
    resp_billable = client.get("/api/work-orders", params={"only_billable": "true"})
    assert resp_billable.status_code == 200
    billable = resp_billable.json()
    assert len(billable) >= 18
    assert all(wo["faturavel_extra"] is True for wo in billable)

    # Simulate creating a new billable work order on MedPlus (excluded compressor)
    resp_create = client.post(
        "/api/work-orders",
        json={
            "contract_id": "PMOC-001",
            "tipo_os_auvo": "CORRETIVA",
            "data_exec": "2026-12-29",
            "tag_equipamento": "VRF-MP-01",
            "descricao_tecnico": "Substituição de compressor scroll queimado na condensadora VRF.",
            "peca_custo_est_rs": 4000.0,
        },
    )
    assert resp_create.status_code == 201
    created = resp_create.json()
    assert created["faturavel_extra"] is True
    assert created["categoria_motivo"] == "PECA_EXCLUIDA"
    assert created["valor_estimado_faturavel_rs"] == pytest.approx(5400.0, abs=0.01)
    assert created["texto_orcamento_whatsapp"]

    # Update status to FATURADO (auto-populates valor_faturado_extra_rs)
    os_num = created["os_num"]
    resp_status = client.patch(
        f"/api/work-orders/{os_num}/status",
        json={"status_faturamento": "FATURADO"},
    )
    assert resp_status.status_code == 200
    updated = resp_status.json()
    assert updated["status_faturamento"] == "FATURADO"
    assert updated["valor_faturado_extra_rs"] == pytest.approx(5400.0, abs=0.01)

    # Batch re-audit endpoint
    resp_audit = client.post("/api/work-orders/audit")
    assert resp_audit.status_code == 200
    audit_res = resp_audit.json()
    assert audit_res["total_auditadas"] == 31
    assert audit_res["total_faturaveis_extra"] == len(billable) + 1


def test_ipca_overdue_and_mark_notified(client: TestClient) -> None:
    resp = client.get("/api/ipca/overdue")
    assert resp.status_code == 200
    items = resp.json()
    overdue_only = [i for i in items if i["status_ipca"] == "ATRASADO"]
    upcoming_only = [i for i in items if i["status_ipca"] == "VENCE_30D"]
    assert len(overdue_only) == 24
    assert len(upcoming_only) >= 3
    assert all(i["texto_notificacao_cliente"] for i in items)

    resp_notify = client.post("/api/ipca/PMOC-001/mark-notified")
    assert resp_notify.status_code == 200
    assert resp_notify.json()["status_ipca_notificacao"] == "NOTIFICADO"


def test_all_exports_html_csv_and_xlsx(client: TestClient) -> None:
    # 1. Executive HTML report (printable Save-as-PDF)
    resp_html = client.get("/api/exports/executive-report.html")
    assert resp_html.status_code == 200
    assert "text/html" in resp_html.headers["content-type"]
    html_text = resp_html.text
    assert "@media print" in html_text
    assert "ClimaForte" in html_text
    assert "OS-8429" in html_text

    # 2. Executive CSV (UTF-8 BOM)
    resp_csv = client.get("/api/exports/executive-report.csv")
    assert resp_csv.status_code == 200
    assert resp_csv.content.startswith(b"\xef\xbb\xbf")
    csv_text = resp_csv.content.decode("utf-8-sig")
    assert "OS_EXTRA" in csv_text
    assert "REAJUSTE_IPCA" in csv_text

    # 3. Offline Fallback CSV (Plano B)
    resp_off_csv = client.get("/api/exports/offline-fallback.csv")
    assert resp_off_csv.status_code == 200
    assert resp_off_csv.content.startswith(b"\xef\xbb\xbf")
    off_csv_text = resp_off_csv.content.decode("utf-8-sig")
    assert "PMOC-001" in off_csv_text
    assert "Rede Clínicas MedPlus" in off_csv_text

    # 4. Offline Fallback XLSX (Plano B — 3 styled sheets)
    resp_xlsx = client.get("/api/exports/offline-fallback.xlsx")
    assert resp_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(resp_xlsx.content))
    assert wb.sheetnames == ["Cobertura_Aprovada", "OS_Faturaveis_Extra", "Reajustes_IPCA"]
    assert wb["Cobertura_Aprovada"].max_row == 37  # header + 36 contracts
    assert wb["OS_Faturaveis_Extra"].max_row >= 19
    assert wb["Reajustes_IPCA"].max_row >= 25  # header + 24 overdue (+ upcoming)


def test_unknown_api_route_returns_json_404(client: TestClient) -> None:
    resp = client.get("/api/nonexistent-endpoint")
    assert resp.status_code == 404
    assert "detail" in resp.json()
