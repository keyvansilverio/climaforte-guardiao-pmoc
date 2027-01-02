"""Pure deterministic Python rules engine for PMOC contracts (zero LLM, zero DB, zero web).

Golden FDE Rule:
All date arithmetic, contract validity, compounded IPCA lag, visit franchise counts,
Annex equipment checks, and financial math MUST run in deterministic Python — never in an LLM.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Literal

MARKUP_PECAS_COMERCIAL = 1.35
DEFAULT_LABOR_ONLY_FEE_RS = 420.0
DEFAULT_IPCA_ANNUAL_RATE = 0.051
DEFAULT_REFERENCE_DATE = date(2027, 1, 1)

CORRECTIVE_OS_TYPES = {"CORRETIVA", "EMERGENCIAL"}

_MONTH_PT: dict[int, str] = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Março",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}

_THIRD_PARTY_KEYWORDS = (
    "pedreiro",
    "furou",
    "perfur",
    "obra",
    "reforma",
    "terceiro",
    "mau uso",
    "vandalismo",
    "queda de objeto",
    "empilhadeira",
    "batida",
    "acidente",
    "negligencia",
    "furadeira",
    "prego",
    "danificado por",
)

_OUT_OF_ANNEX_KEYWORDS = (
    "sem tag",
    "maquina nova",
    "equipamento novo",
    "fora do anexo",
    "sem aditivo",
    "nao consta no anexo",
    "nao cadastrad",
    "fora do pmoc",
    "novo split",
)

_RETURN_VISIT_KEYWORDS = (
    "retorno agendado",
    "aguardando peca",
    "aguardando aprovacao",
    "visita de retorno",
    "apenas diagnostico",
    "orcamento pendente",
)

_EXCLUDED_PART_SYNONYMS: dict[str, tuple[str, ...]] = {
    "compressor": ("compressor", "compressores"),
    "placa": (
        "placa inversora",
        "placa principal",
        "placa eletronica",
        "placa de comando",
        "placa mae",
        "inversora",
        "inversor",
        "inverter",
        "pcb",
    ),
    "inversor": ("inversor", "inversora", "inverter", "placa inversora"),
    "serpentina": ("serpentina", "trocador de calor", "condensadora furada"),
    "valvula": (
        "valvula de expansao",
        "valvula expansao",
        "eev",
        "linha frigorigen",
    ),
    "chiller": ("valvula de expansao", "valvula expansao", "compressor", "linha frigorigen"),
    "motor": ("motor ventilador", "motor do ventilador"),
    "gas": ("carga de gas", "carga gas", "r410a", "r-410a", "r22", "r32", "fluido refrigerante"),
}


def format_brl(value: float) -> str:
    """Format a float as Brazilian currency (e.g. R$ 5.251,50)."""
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def normalize_text(text: str | None) -> str:
    """Lowercase and strip accents for deterministic PT-BR matching."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def _get(obj: Any, attr: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(attr, default)
    return getattr(obj, attr, default)


def _get_cobertura(contract: Any) -> dict[str, Any]:
    raw = _get(contract, "cobertura_pecas_json", None)
    if raw is None:
        raw = _get(contract, "cobertura_pecas", {})
    if hasattr(raw, "model_dump"):
        return raw.model_dump()
    return dict(raw or {})


def _get_equipamentos_anexo(contract: Any) -> list[dict[str, Any]]:
    raw = _get(contract, "equipamentos_anexo_json", None)
    if raw is None:
        raw = _get(contract, "equipamentos_anexo", [])
    result: list[dict[str, Any]] = []
    for item in raw or []:
        if hasattr(item, "model_dump"):
            result.append(item.model_dump())
        elif isinstance(item, dict):
            result.append(item)
    return result


def _parse_iso_date(raw: Any, fallback: date) -> date:
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return date.fromisoformat(raw.strip()[:10])
        except ValueError:
            return fallback
    return fallback


# ---------------------------------------------------------------------------
# 1. Deterministic Contract Validity & IPCA Lag Calculator
# ---------------------------------------------------------------------------


def check_contract_validity(
    contract: Any,
    ref_date: date | str | None = None,
    term_months: int = 12,
) -> dict[str, Any]:
    """Deterministically evaluate contract validity window and tacit renewal status."""
    ref = _parse_iso_date(ref_date, DEFAULT_REFERENCE_DATE)
    start_raw = _get(contract, "data_inicio", None)
    data_inicio = _parse_iso_date(start_raw, date(ref.year - 1, ref.month, 1))
    renovacao_tacita = bool(_get(contract, "renovacao_tacita", True))
    duracao = int(_get(contract, "prazo_meses", term_months) or term_months)

    end_year = data_inicio.year + (data_inicio.month - 1 + duracao) // 12
    end_month = (data_inicio.month - 1 + duracao) % 12 + 1
    end_day = min(data_inicio.day, 28)
    data_fim_inicial = date(end_year, end_month, end_day)

    dias_ate_fim = (data_fim_inicial - ref).days
    if dias_ate_fim < 0:
        status_vigencia = "RENOVACAO_TACITA" if renovacao_tacita else "VENCIDO"
    elif dias_ate_fim <= 30:
        status_vigencia = "VENCE_30D"
    else:
        status_vigencia = "VIGENTE"

    return {
        "data_inicio": data_inicio.isoformat(),
        "data_fim_vigencia_inicial": data_fim_inicial.isoformat(),
        "dias_para_vencimento": dias_ate_fim,
        "renovacao_tacita": renovacao_tacita,
        "status_vigencia": status_vigencia,
    }


def check_ipca_lag(
    contract: Any,
    ref_date: date | str | None = None,
    annual_rate: float = DEFAULT_IPCA_ANNUAL_RATE,
) -> dict[str, Any]:
    """Deterministically calculate overdue compounded IPCA readjustment cycles & monthly loss."""
    ref = _parse_iso_date(ref_date, DEFAULT_REFERENCE_DATE)
    rate = float(annual_rate)

    mensalidade = float(_get(contract, "mensalidade_atual_rs", 0.0) or 0.0)
    mes_aniv = max(1, min(12, int(_get(contract, "mes_aniversario_reajuste", 1) or 1)))
    ano_ultimo = int(_get(contract, "ano_ultimo_reajuste", ref.year) or ref.year)
    indice = str(_get(contract, "indice_reajuste", "IPCA") or "IPCA")

    ciclos_atrasados = 0
    check_year = ano_ultimo + 1
    while date(check_year, mes_aniv, 1) < ref:
        ciclos_atrasados += 1
        check_year += 1

    next_due = date(ano_ultimo + 1, mes_aniv, 1)

    if ciclos_atrasados > 0:
        factor = (1.0 + rate) ** ciclos_atrasados
        percentual_acumulado = round((factor - 1.0) * 100.0, 2)
        novo_valor_sugerido = round(mensalidade * factor, 2)
        perda_mensal = round(novo_valor_sugerido - mensalidade, 2)
        status: Literal["ATRASADO", "VENCE_30D", "EM_DIA"] = "ATRASADO"
    elif ref <= next_due <= (ref + timedelta(days=35)):
        factor = 1.0 + rate
        percentual_acumulado = round(rate * 100.0, 2)
        novo_valor_sugerido = round(mensalidade * factor, 2)
        perda_mensal = 0.0
        status = "VENCE_30D"
    else:
        percentual_acumulado = 0.0
        novo_valor_sugerido = round(mensalidade, 2)
        perda_mensal = 0.0
        status = "EM_DIA"

    validity = check_contract_validity(contract, ref_date=ref)

    return {
        "contrato_id": _get(contract, "contrato_id", ""),
        "cliente_nome": _get(contract, "cliente_nome", ""),
        "indice_reajuste": indice,
        "mensalidade_atual_rs": round(mensalidade, 2),
        "data_referencia": ref.isoformat(),
        "proximo_aniversario": next_due.isoformat(),
        "ciclos_atrasados": ciclos_atrasados,
        "percentual_acumulado": percentual_acumulado,
        "novo_valor_sugerido_rs": novo_valor_sugerido,
        "perda_mensal_rs": perda_mensal,
        "perda_anual_est_rs": round(perda_mensal * 12.0, 2),
        "status": status,
        "ipca_atrasado": status == "ATRASADO",
        "vigencia": validity,
    }


def build_ipca_notification_text(contract: Any, ipca_info: dict[str, Any]) -> str:
    """Generate a polite, ready-to-send client notice for contractual IPCA readjustment."""
    cliente = _get(contract, "cliente_nome", "Cliente")
    indice = _get(contract, "indice_reajuste", "IPCA")
    mes = _MONTH_PT.get(int(_get(contract, "mes_aniversario_reajuste", 1)), "Aniversário")
    mensalidade = float(_get(contract, "mensalidade_atual_rs", 0.0))
    novo_valor = float(ipca_info["novo_valor_sugerido_rs"])
    pct = float(ipca_info["percentual_acumulado"])
    ciclos = int(ipca_info["ciclos_atrasados"])

    if ipca_info["status"] == "ATRASADO":
        ciclo_txt = "1 ciclo anual" if ciclos == 1 else f"{ciclos} ciclos anuais acumulados"
        return (
            f"Prezada equipe {cliente}, conforme cláusula de reajuste anual do nosso contrato PMOC "
            f"(aniversário em {mes}, índice {indice}), comunicamos a atualização referente a {ciclo_txt} "
            f"({pct:.2f}% acumulado): mensalidade de {format_brl(mensalidade)} para "
            f"{format_brl(novo_valor)} a partir do próximo faturamento. Seguimos à disposição — ClimaForte."
        )
    return (
        f"Prezada equipe {cliente}, lembramos que o aniversário anual do contrato PMOC ocorre em {mes}. "
        f"A previsão de atualização pelo índice {indice} ({pct:.2f}%) ajusta a mensalidade de "
        f"{format_brl(mensalidade)} para {format_brl(novo_valor)}. Seguimos à disposição — ClimaForte."
    )


# ---------------------------------------------------------------------------
# 2. Coverage Traffic-Light & Atendimento WhatsApp Template
# ---------------------------------------------------------------------------


def compute_semaforo_cobertura(
    contract: Any,
    visitas_mes_atual: int = 0,
) -> tuple[Literal["VERDE", "AMARELO", "VERMELHO"], str]:
    """Compute traffic-light status for Atendimento (human-in-the-loop lookup)."""
    status_revisao = str(_get(contract, "status_revisao", "PENDENTE_JURIDICO")).upper()
    cobertura = _get_cobertura(contract)
    tipo_cob = str(cobertura.get("tipo", "DESGASTE_LEVE")).upper()
    franquia = _get(contract, "franquia_corretivas_mes", None)
    taxa_exc = float(_get(contract, "taxa_visita_excedente_rs", 0.0) or 0.0)
    pecas_exc = cobertura.get("pecas_excluidas") or []
    teto = cobertura.get("teto_peca_rs")

    if status_revisao != "APROVADO_JURIDICO":
        return (
            "VERMELHO",
            "Contrato aguardando validação do Jurídico — não liberar peças ou extras sem confirmar.",
        )

    if franquia is not None and visitas_mes_atual > int(franquia):
        return (
            "VERMELHO",
            f"Franquia estourada ({visitas_mes_atual}/{franquia} visitas no mês) — cobrar taxa "
            f"excedente de {format_brl(taxa_exc)} antes de despachar.",
        )

    if tipo_cob == "SEM_PECAS":
        return (
            "VERMELHO",
            "Contrato SEM cobertura de peças (apenas mão de obra) — enviar orçamento antes de trocar qualquer peça.",
        )

    if franquia is not None and visitas_mes_atual >= int(franquia):
        return (
            "AMARELO",
            f"Franquia no limite ({visitas_mes_atual}/{franquia} visitas) — próxima corretiva gera cobrança extra de {format_brl(taxa_exc)}.",
        )

    if pecas_exc or teto is not None:
        ressalvas: list[str] = []
        if teto is not None:
            ressalvas.append(f"teto de {format_brl(float(teto))}")
        if pecas_exc:
            ressalvas.append(f"exclui {', '.join(pecas_exc[:3])}")
        return (
            "AMARELO",
            f"Coberto com ressalvas ({'; '.join(ressalvas)}) — conferir tag do Anexo e motivo da falha.",
        )

    return (
        "VERDE",
        "Contrato aprovado e cobertura ativa — atenção apenas a dano de terceiros e equipamentos fora do Anexo.",
    )


def build_contract_whatsapp_template(contract: Any, visitas_mes_atual: int = 0) -> str:
    """Build a ready-to-copy WhatsApp budget message (zero automated sending / anti-ban)."""
    cliente = _get(contract, "cliente_nome", "Cliente")
    cobertura = _get_cobertura(contract)
    tipo_cob = str(cobertura.get("tipo", "DESGASTE_LEVE")).upper()
    franquia = _get(contract, "franquia_corretivas_mes", None)
    taxa_exc = float(_get(contract, "taxa_visita_excedente_rs", 0.0) or 0.0)
    clausula_pecas = cobertura.get("clausula_pecas") or "Cláusula de Cobertura de Peças"
    sla_suspende = bool(_get(contract, "sla_suspende_sem_aprovacao", True))

    motivos: list[str] = []
    if franquia is not None and visitas_mes_atual >= int(franquia):
        motivos.append(
            f"a franquia mensal de {franquia} visitas corretivas já foi atingida "
            f"(taxa de visita adicional: {format_brl(taxa_exc)})"
        )
    if tipo_cob == "SEM_PECAS":
        motivos.append(
            f"conforme {clausula_pecas}, o contrato contempla mão de obra e exige aprovação prévia para peças"
        )
    else:
        excl = cobertura.get("pecas_excluidas") or []
        if excl:
            motivos.append(
                f"conforme {clausula_pecas}, componentes como {', '.join(excl[:3])} não estão inclusos na mensalidade"
            )
        else:
            motivos.append(
                f"o atendimento/item identificado está fora do escopo padrão previsto na {clausula_pecas}"
            )

    sla_note = (
        " Lembramos que, conforme previsto em contrato, o prazo de SLA fica suspenso até a "
        "aprovação formal deste orçamento."
        if sla_suspende
        else ""
    )

    return (
        f"Olá, equipe {cliente}! Tudo bem? Aqui é da equipe de Atendimento ClimaForte. "
        f"Sobre o chamado aberto, informamos que {'; e '.join(motivos)}. "
        f"Podemos enviar o orçamento para sua aprovação e liberar o técnico em seguida?{sla_note}"
    )


# ---------------------------------------------------------------------------
# 3. Deterministic Service Order Exclusion & Billing Rules
# ---------------------------------------------------------------------------


def extract_gas_kg(norm_desc: str) -> float:
    """Extract refrigerant gas quantity in kilograms from normalized technician text."""
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*kg", norm_desc)
    if not m:
        return 0.0
    try:
        return float(m.group(1).replace(",", "."))
    except ValueError:
        return 0.0


def match_excluded_part(norm_desc: str, cobertura: dict[str, Any]) -> str | None:
    """Deterministically match free-text description against contract's excluded parts."""
    pecas_excluidas = cobertura.get("pecas_excluidas") or []
    for excluded_item in pecas_excluidas:
        norm_excl = normalize_text(excluded_item)
        if not norm_excl:
            continue
        if len(norm_excl) >= 4 and norm_excl in norm_desc:
            return excluded_item
        for stem, synonyms in _EXCLUDED_PART_SYNONYMS.items():
            if stem in norm_excl:
                for syn in synonyms:
                    if syn in norm_desc:
                        if stem == "gas":
                            gas_allowed = float(cobertura.get("gas_kg_ano_incluido") or 0.0)
                            gas_used = extract_gas_kg(norm_desc)
                            if gas_allowed > 0 and gas_used > 0 and gas_used <= gas_allowed:
                                continue
                        return excluded_item
    return None


def build_wo_whatsapp_message(
    wo: Any,
    contract: Any,
    motivo: str,
    clausula: str,
    valor_estimado: float,
) -> str:
    """Build polite approval message citing the exact contract clause and estimated amount."""
    cliente = _get(contract, "cliente_nome", _get(wo, "cliente_nome", "Cliente"))
    os_num = _get(wo, "os_num", "OS")
    tag = _get(wo, "tag_equipamento")
    tag_txt = f" (equipamento {tag})" if tag else ""
    sla_suspende = bool(_get(contract, "sla_suspende_sem_aprovacao", True))
    sla_txt = (
        " Lembramos que o prazo de SLA permanece suspenso até a aprovação formal deste orçamento."
        if sla_suspende
        else ""
    )
    return (
        f"Olá, equipe {cliente}! Referente à {os_num}{tag_txt}, identificamos que o atendimento "
        f"se enquadra como faturamento extra conforme {clausula}: {motivo}. "
        f"Valor estimado para aprovação: {format_brl(valor_estimado)}. "
        f"Aguardamos seu OK para prosseguir com a execução/faturamento.{sla_txt}"
    )


def audit_service_order(
    wo: Any,
    contract: Any,
    visitas_mes_atual: int = 1,
) -> dict[str, Any]:
    """Pure deterministic audit of a PMOC service order (no LLM, no DB, read-only).

    Checks:
    - Return/diagnostic visits and routine preventive calls with R$ 0 cost
    - Monthly corrective visit franchise limit
    - Equipment Annex tag registration (Cláusula 3.2)
    - Parts policy (`SEM_PECAS` and `teto_peca_rs`)
    - Third-party/construction damage (`Cláusula 7.4`)
    - Excluded parts catalog & annual refrigerant gas quota
    """
    tipo_os = str(_get(wo, "tipo_os_auvo", "CORRETIVA") or "CORRETIVA").upper()
    desc = str(_get(wo, "descricao_tecnico", "") or "")
    norm_desc = normalize_text(desc)
    peca_custo = float(_get(wo, "peca_custo_est_rs", 0.0) or 0.0)
    tag_eq = (_get(wo, "tag_equipamento") or "").strip()

    cobertura = _get_cobertura(contract)
    tipo_cob = str(cobertura.get("tipo", "DESGASTE_LEVE")).upper()
    teto_peca = cobertura.get("teto_peca_rs")
    gas_incluido = float(cobertura.get("gas_kg_ano_incluido") or 0.0)
    dano_terceiro_excluido = bool(cobertura.get("dano_terceiro_excluido", True))
    clausula_pecas = cobertura.get("clausula_pecas") or "Cláusula de Cobertura de Peças"
    clausula_dano = (
        cobertura.get("clausula_dano_terceiro")
        or "Cláusula 7.4 (Exclusão por dano de terceiros)"
    )

    franquia = _get(contract, "franquia_corretivas_mes", None)
    taxa_excedente = float(_get(contract, "taxa_visita_excedente_rs", 0.0) or 0.0)
    equipamentos_anexo = _get_equipamentos_anexo(contract)

    # Short-circuit: pure return trip or diagnostic with R$ 0 cost
    is_return_visit = tipo_os == "RETORNO" or (
        peca_custo == 0.0
        and any(kw in norm_desc for kw in _RETURN_VISIT_KEYWORDS)
        and not any(kw in norm_desc for kw in _THIRD_PARTY_KEYWORDS)
    )
    if is_return_visit:
        return {
            "faturavel_extra": False,
            "valor_estimado_faturavel_rs": 0.0,
            "motivo_resumido": "Visita de retorno/diagnóstico sem custo adicional faturável.",
            "categoria_motivo": "COBERTO",
            "clausula_referencia": "Escopo PMOC",
            "alertas_regra": [],
            "texto_orcamento_whatsapp": None,
            "human_review_required": False,
        }

    is_corrective = tipo_os in CORRECTIVE_OS_TYPES
    if (
        tipo_os == "PREVENTIVA"
        and peca_custo == 0.0
        and not any(kw in norm_desc for kw in _THIRD_PARTY_KEYWORDS)
    ):
        return {
            "faturavel_extra": False,
            "valor_estimado_faturavel_rs": 0.0,
            "motivo_resumido": "Manutenção preventiva de rotina coberta pela mensalidade PMOC.",
            "categoria_motivo": "COBERTO",
            "clausula_referencia": "Rotina Preventiva PMOC",
            "alertas_regra": [],
            "texto_orcamento_whatsapp": None,
            "human_review_required": False,
        }

    alertas: list[str] = []
    reasons: list[str] = []
    clausulas: list[str] = []

    franquia_excedida = False
    fora_do_anexo = False
    dano_terceiro = False
    peca_excluida = False

    # 1A. Franchise check
    if is_corrective and franquia is not None and visitas_mes_atual > int(franquia):
        franquia_excedida = True
        alertas.append(
            f"FRANQUIA_EXCEDIDA: {visitas_mes_atual}ª visita corretiva no mês "
            f"(franquia contratual: {franquia}/mês; taxa excedente: {format_brl(taxa_excedente)})"
        )
        reasons.append(f"{visitas_mes_atual}ª visita corretiva excede a franquia de {franquia}/mês")
        clausulas.append("Cláusula de Franquia de Visitas")

    # 1B. Equipment Annex tag check
    valid_tags = {
        str(eq.get("tag", "")).strip().upper() for eq in equipamentos_anexo if eq.get("tag")
    }
    text_mentions_unlisted = any(kw in norm_desc for kw in _OUT_OF_ANNEX_KEYWORDS)
    if is_corrective and (
        text_mentions_unlisted
        or (
            valid_tags
            and (
                (tag_eq and tag_eq.upper() not in valid_tags)
                or (not tag_eq and peca_custo > 0.0)
            )
        )
    ):
        fora_do_anexo = True
        tag_desc = (
            f"tag '{tag_eq}' não consta no Anexo"
            if tag_eq
            else "equipamento sem tag PMOC cadastrada no Anexo"
        )
        alertas.append(f"FORA_DO_ANEXO: {tag_desc} (Cláusula 3.2 / Anexo)")
        reasons.append(f"Equipamento fora do Anexo contratual ({tag_desc})")
        clausulas.append("Cláusula 3.2 / Anexo de Equipamentos")

    # 1C. Parts policy (SEM_PECAS / teto_peca_rs)
    if tipo_cob == "SEM_PECAS" and peca_custo > 0.0:
        peca_excluida = True
        alertas.append(
            f"SEM_COBERTURA_PECAS: contrato prevê somente mão de obra (peça estimada em {format_brl(peca_custo)})"
        )
        reasons.append("Contrato sem cobertura de peças (somente mão de obra)")
        clausulas.append(clausula_pecas)
    elif teto_peca is not None and peca_custo > float(teto_peca):
        peca_excluida = True
        alertas.append(
            f"TETO_PECA_EXCEDIDO: custo da peça ({format_brl(peca_custo)}) ultrapassa teto contratual de {format_brl(float(teto_peca))}"
        )
        reasons.append(
            f"Custo da peça ({format_brl(peca_custo)}) excede teto contratual de {format_brl(float(teto_peca))}"
        )
        clausulas.append(clausula_pecas)

    # 2A. Third-party damage / construction / misuse
    if dano_terceiro_excluido and any(kw in norm_desc for kw in _THIRD_PARTY_KEYWORDS):
        dano_terceiro = True
        alertas.append(f"DANO_TERCEIRO: indício de dano por terceiro/obra/mau uso ({clausula_dano})")
        reasons.append("Dano causado por terceiro/obra/mau uso excluído da cobertura")
        clausulas.append(clausula_dano)

    # 2B. Excluded parts catalog
    matched_part = match_excluded_part(norm_desc, cobertura)
    if matched_part and (peca_custo > 0.0 or is_corrective):
        peca_excluida = True
        alertas.append(f"PECA_EXCLUIDA: '{matched_part}' consta na lista de exclusões ({clausula_pecas})")
        if not any("excluída" in r.lower() or "sem cobertura" in r.lower() for r in reasons):
            reasons.append(f"Peça/item excluído do contrato ({matched_part})")
        clausulas.append(clausula_pecas)

    # 2C. Refrigerant gas annual quota check
    gas_used = extract_gas_kg(norm_desc)
    if gas_used > 0.0 and gas_incluido > 0.0 and gas_used > gas_incluido:
        peca_excluida = True
        alertas.append(
            f"GAS_EXCEDENTE: uso de {gas_used:g}kg de gás excede limite anual incluído ({gas_incluido:g}kg)"
        )
        reasons.append(f"Carga de gás ({gas_used:g}kg) acima do limite anual ({gas_incluido:g}kg)")
        clausulas.append(clausula_pecas)

    faturavel_extra = any([franquia_excedida, fora_do_anexo, dano_terceiro, peca_excluida])
    if not faturavel_extra:
        return {
            "faturavel_extra": False,
            "valor_estimado_faturavel_rs": 0.0,
            "motivo_resumido": "Atendimento dentro das regras de cobertura do contrato PMOC.",
            "categoria_motivo": "COBERTO",
            "clausula_referencia": "Cobertura Contratual",
            "alertas_regra": [],
            "texto_orcamento_whatsapp": None,
            "human_review_required": False,
        }

    # Primary category classification
    if dano_terceiro:
        categoria = "DANO_TERCEIRO"
    elif fora_do_anexo:
        categoria = "FORA_DO_ANEXO"
    elif franquia_excedida and (peca_custo == 0.0 or taxa_excedente >= peca_custo):
        categoria = "FRANQUIA_EXCEDIDA"
    elif peca_excluida:
        categoria = "PECA_EXCLUIDA"
    else:
        categoria = "FRANQUIA_EXCEDIDA"

    # Compute estimated billable revenue without double-counting
    valor_estimado = 0.0
    if peca_custo > 0.0 and (peca_excluida or dano_terceiro or fora_do_anexo):
        valor_estimado += peca_custo * MARKUP_PECAS_COMERCIAL
    if franquia_excedida:
        valor_estimado += taxa_excedente if taxa_excedente > 0.0 else DEFAULT_LABOR_ONLY_FEE_RS
    if valor_estimado == 0.0:
        valor_estimado = taxa_excedente if taxa_excedente > 0.0 else DEFAULT_LABOR_ONLY_FEE_RS

    valor_estimado = round(valor_estimado, 2)
    unique_clausulas = list(dict.fromkeys(c for c in clausulas if c))
    unique_reasons = list(dict.fromkeys(r for r in reasons if r))
    clausula_ref = " + ".join(unique_clausulas) if unique_clausulas else "Cláusula Contratual"
    motivo_resumido = "; ".join(unique_reasons)

    whatsapp_msg = build_wo_whatsapp_message(
        wo=wo,
        contract=contract,
        motivo=motivo_resumido,
        clausula=clausula_ref,
        valor_estimado=valor_estimado,
    )

    return {
        "faturavel_extra": True,
        "valor_estimado_faturavel_rs": valor_estimado,
        "motivo_resumido": motivo_resumido,
        "categoria_motivo": categoria,
        "clausula_referencia": clausula_ref,
        "alertas_regra": alertas,
        "texto_orcamento_whatsapp": whatsapp_msg,
        "human_review_required": True,
    }
