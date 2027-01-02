"""Automated Eval Runner (CLI + pytest) comparing v1 Baseline vs v2 Hybrid FDE.

Run via CLI:
    backend/.venv/bin/python evals/run_evals.py

Run via pytest:
    backend/.venv/bin/pytest evals/run_evals.py -v
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.extractor import extract_contract_clauses  # noqa: E402
from src.rules_engine import audit_service_order, check_ipca_lag  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "golden_dataset.json"
REPORT_PATH = Path(__file__).resolve().parent / "last_eval_report.json"
CPF_REGEX = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")


# ---------------------------------------------------------------------------
# v1 Baseline (Legacy Spreadsheet-Era Behavior — BEFORE FDE Refactor)
# ---------------------------------------------------------------------------


def _v1_naive_audit_os(wo: dict[str, Any]) -> dict[str, Any]:
    """Represents ClimaForte's old manual spreadsheet ('Ativo: Sim/Não').

    Opens every call as covered unless the technician writes 'avulso' explicitly.
    No franchise counter, no Annex tag check, no gas quota, no clause citation.
    """
    desc = (wo.get("descricao_tecnico") or "").lower()
    if "avulso" in desc:
        return {
            "faturavel_extra": True,
            "categoria_motivo": "AVULSO",
            "valor_estimado_faturavel_rs": float(wo.get("peca_custo_est_rs") or 0.0),
        }
    return {
        "faturavel_extra": False,
        "categoria_motivo": "COBERTO",
        "valor_estimado_faturavel_rs": 0.0,
    }


def _v1_naive_ipca(contract: dict[str, Any], annual_rate: float) -> dict[str, Any]:
    """Legacy finance spreadsheet: repeats old fee with no automatic anniversary alert."""
    return {
        "status": "EM_DIA",
        "ciclos_atrasados": 0,
        "perda_mensal_rs": 0.0,
    }


def _v1_naive_extract_pdf(pdf_bytes: bytes, filename: str) -> dict[str, Any]:
    """Legacy raw text extraction: no PII scrubbing, no OCR normalization, no page citations."""
    import io

    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        raw = "\n".join((p.extract_text() or "") for p in reader.pages)
    except Exception:
        raw = ""
    return {
        "raw_text": raw,
        "status_revisao": "AUTO_APROVADO",
        "citacoes_pdf": [],
        "confianca_baixa_motivo": None,
    }


# ---------------------------------------------------------------------------
# Metrics Computation
# ---------------------------------------------------------------------------


def _prf1(tp: int, fp: int, fn: int) -> dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "precision": round(precision * 100.0, 1),
        "recall": round(recall * 100.0, 1),
        "f1": round(f1 * 100.0, 1),
    }


def evaluate_all(dataset_path: Path = DATASET_PATH) -> dict[str, Any]:
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    ref_date = dataset["metadata"]["reference_date"]
    annual_rate = float(dataset["metadata"]["ipca_annual_rate"])

    # --- 1. Service Order Audit (v1 vs v2) ---
    v1_tp = v1_fp = v1_fn = 0
    v2_tp = v2_fp = v2_fn = 0
    v1_cat_ok = v2_cat_ok = 0
    v1_mae_sum = v2_mae_sum = 0.0
    os_cases = dataset["service_order_cases"]

    for case in os_cases:
        exp_bill = bool(case["expected_billable"])
        exp_cat = case["expected_category"]
        exp_amt = float(case["expected_amount_rs"])

        r1 = _v1_naive_audit_os(case["wo"])
        if r1["faturavel_extra"] and exp_bill:
            v1_tp += 1
        elif r1["faturavel_extra"] and not exp_bill:
            v1_fp += 1
        elif not r1["faturavel_extra"] and exp_bill:
            v1_fn += 1
        if r1["categoria_motivo"] == exp_cat:
            v1_cat_ok += 1
        v1_mae_sum += abs(float(r1["valor_estimado_faturavel_rs"]) - exp_amt)

        r2 = audit_service_order(
            case["wo"], case["contract"], visitas_mes_atual=int(case["visits_in_month"])
        )
        if r2["faturavel_extra"] and exp_bill:
            v2_tp += 1
        elif r2["faturavel_extra"] and not exp_bill:
            v2_fp += 1
        elif not r2["faturavel_extra"] and exp_bill:
            v2_fn += 1
        if r2["categoria_motivo"] == exp_cat:
            v2_cat_ok += 1
        v2_mae_sum += abs(float(r2["valor_estimado_faturavel_rs"]) - exp_amt)

    # --- 2. IPCA Lag Deterministic Math (v1 vs v2) ---
    ipca_cases = dataset["ipca_cases"]
    v1_ipca_ok = v2_ipca_ok = 0
    for case in ipca_cases:
        r1 = _v1_naive_ipca(case["contract"], annual_rate)
        if r1["status"] == case["expected_status"] and r1["ciclos_atrasados"] == case["expected_cycles"]:
            v1_ipca_ok += 1

        r2 = check_ipca_lag(case["contract"], ref_date=ref_date, annual_rate=annual_rate)
        if (
            r2["status"] == case["expected_status"]
            and r2["ciclos_atrasados"] == case["expected_cycles"]
            and abs(r2["perda_mensal_rs"] - case["expected_loss_rs"]) <= 0.02
            and abs(r2["novo_valor_sugerido_rs"] - case["expected_new_value_rs"]) <= 0.02
        ):
            v2_ipca_ok += 1

    # --- 3. PDF Extraction, Citation Grounding, OCR Flags & LGPD PII Zero-Leak ---
    pdf_cases = dataset["pdf_extraction_cases"]
    v1_pii_clean = v2_pii_clean = 0
    v1_citations_ok = v2_citations_ok = 0
    v1_lowconf_ok = v2_lowconf_ok = 0
    lowconf_total = 0

    for case in pdf_cases:
        pdf_bytes = (REPO_ROOT / case["file"]).read_bytes()
        r1 = _v1_naive_extract_pdf(pdf_bytes, Path(case["file"]).name)
        r1_ser = json.dumps(r1, ensure_ascii=False)
        if CPF_REGEX.search(r1_ser) is None:
            v1_pii_clean += 1
        if r1.get("citacoes_pdf"):
            v1_citations_ok += 1

        r2 = extract_contract_clauses(pdf_bytes, Path(case["file"]).name, api_key="")
        r2_ser = json.dumps(r2, ensure_ascii=False)
        if CPF_REGEX.search(r2_ser) is None:
            v2_pii_clean += 1

        cits = r2.get("citacoes_pdf") or []
        if cits and all(
            isinstance(c.get("citacao_pagina"), int)
            and c["citacao_pagina"] >= 1
            and len(str(c.get("trecho_literal") or "")) >= 5
            for c in cits
        ):
            v2_citations_ok += 1

        if case.get("expected_low_confidence_flag"):
            lowconf_total += 1
            if r1.get("confianca_baixa_motivo"):
                v1_lowconf_ok += 1
            if r2.get("confianca_baixa_motivo"):
                v2_lowconf_ok += 1

        # Spot-check structured numeric extraction on OCR-noisy contract
        if "expected_mensalidade_rs" in case:
            assert abs(r2["mensalidade_atual_rs"] - case["expected_mensalidade_rs"]) <= 0.01, (
                f"{case['id']}: esperado mensalidade {case['expected_mensalidade_rs']}, "
                f"obtido {r2['mensalidade_atual_rs']}"
            )
            assert r2["franquia_corretivas_mes"] == case["expected_franquia"]
            assert r2["cobertura_pecas"]["tipo"] == case["expected_tipo_cobertura"]

    n_os = len(os_cases)
    n_ipca = len(ipca_cases)
    n_pdf = len(pdf_cases)

    report = {
        "reference_date": ref_date,
        "dataset_sizes": {"pdf": n_pdf, "ipca": n_ipca, "service_orders": n_os},
        "v1_baseline": {
            "os_billable": _prf1(v1_tp, v1_fp, v1_fn),
            "os_category_acc_pct": round(v1_cat_ok / n_os * 100.0, 1),
            "os_amount_mae_rs": round(v1_mae_sum / n_os, 2),
            "ipca_exact_match_pct": round(v1_ipca_ok / n_ipca * 100.0, 1),
            "citation_grounding_pct": round(v1_citations_ok / n_pdf * 100.0, 1),
            "pii_zero_leak_pct": round(v1_pii_clean / n_pdf * 100.0, 1),
            "scanned_ocr_flag_pct": round(v1_lowconf_ok / lowconf_total * 100.0, 1)
            if lowconf_total
            else 100.0,
        },
        "v2_hybrid_fde": {
            "os_billable": _prf1(v2_tp, v2_fp, v2_fn),
            "os_category_acc_pct": round(v2_cat_ok / n_os * 100.0, 1),
            "os_amount_mae_rs": round(v2_mae_sum / n_os, 2),
            "ipca_exact_match_pct": round(v2_ipca_ok / n_ipca * 100.0, 1),
            "citation_grounding_pct": round(v2_citations_ok / n_pdf * 100.0, 1),
            "pii_zero_leak_pct": round(v2_pii_clean / n_pdf * 100.0, 1),
            "scanned_ocr_flag_pct": round(v2_lowconf_ok / lowconf_total * 100.0, 1)
            if lowconf_total
            else 100.0,
        },
    }
    return report


def format_markdown_table(report: dict[str, Any]) -> str:
    v1 = report["v1_baseline"]
    v2 = report["v2_hybrid_fde"]
    rows = [
        ("Precisão (OS Faturável)", f"{v1['os_billable']['precision']}%", f"{v2['os_billable']['precision']}%"),
        ("Recall (OS Faturável)", f"{v1['os_billable']['recall']}%", f"{v2['os_billable']['recall']}%"),
        ("F1-Score (OS Faturável)", f"{v1['os_billable']['f1']}%", f"{v2['os_billable']['f1']}%"),
        ("Acurácia de Categoria (OS)", f"{v1['os_category_acc_pct']}%", f"{v2['os_category_acc_pct']}%"),
        ("Erro Médio Monetário (MAE R$)", f"R$ {v1['os_amount_mae_rs']:.2f}", f"R$ {v2['os_amount_mae_rs']:.2f}"),
        ("IPCA Exato (ciclos + R$)", f"{v1['ipca_exact_match_pct']}%", f"{v2['ipca_exact_match_pct']}%"),
        ("Citação Verificável (página + trecho)", f"{v1['citation_grounding_pct']}%", f"{v2['citation_grounding_pct']}%"),
        ("Detecção PDF Escaneado / OCR Ruidoso", f"{v1['scanned_ocr_flag_pct']}%", f"{v2['scanned_ocr_flag_pct']}%"),
        ("LGPD — Zero Vazamento de CPF", f"{v1['pii_zero_leak_pct']}%", f"{v2['pii_zero_leak_pct']}%"),
    ]
    lines = [
        "| Métrica | v1 Baseline (Planilha Legada) | v2 Híbrido FDE (`src/`) |",
        "| --- | ---: | ---: |",
    ]
    for label, a, b in rows:
        lines.append(f"| {label} | {a} | **{b}** |")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# pytest-compatible gate
# ---------------------------------------------------------------------------


def test_golden_dataset_eval_gates() -> None:
    report = evaluate_all()
    v2 = report["v2_hybrid_fde"]
    assert v2["os_billable"]["f1"] >= 95.0
    assert v2["os_category_acc_pct"] >= 95.0
    assert v2["os_amount_mae_rs"] == 0.0
    assert v2["ipca_exact_match_pct"] == 100.0
    assert v2["citation_grounding_pct"] == 100.0
    assert v2["pii_zero_leak_pct"] == 100.0
    assert v2["scanned_ocr_flag_pct"] == 100.0


def main() -> int:
    report = evaluate_all()
    REPORT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    sizes = report["dataset_sizes"]
    print(
        f"=== Guardião PMOC Eval Report "
        f"(PDFs: {sizes['pdf']} | IPCA: {sizes['ipca']} | OS: {sizes['service_orders']}) ==="
    )
    print(format_markdown_table(report))
    print(f"\nSalvo em: {REPORT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
