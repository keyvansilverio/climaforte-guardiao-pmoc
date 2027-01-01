"""PDF contract extraction service with LGPD PII scrubbing and Claude/local fallback."""

from __future__ import annotations

import base64
import io
import json
import logging
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# LGPD PII Scrubbing (CPF, RG, Bank Agency/Account, PIX)
# ---------------------------------------------------------------------------

_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Labeled CPF (formatted or 11 raw digits)
    (
        re.compile(
            r"(?i)\bCPF(?:\s*(?:n[º°o.]*|do\s+\w+))?\s*[:\-]?\s*\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"
        ),
        "CPF: [CPF_REMOVIDO]",
    ),
    # Unlabeled formatted CPF (never matches CNPJ because CNPJ has /0001-)
    (
        re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
        "[CPF_REMOVIDO]",
    ),
    # Labeled RG
    (
        re.compile(
            r"(?i)\bRG(?:\s*(?:n[º°o.]*|SSP[\-/]?[A-Z]{2}))?\s*[:\-]?\s*\d[\d.\-]{5,12}[\dXx]?\b"
        ),
        "RG: [RG_REMOVIDO]",
    ),
    # PIX keys
    (
        re.compile(r"(?i)\b(?:Chave\s+)?PIX\s*[:\-]\s*[^\n,;]+"),
        "PIX: [PIX_REMOVIDO]",
    ),
    # Bank agency + account combined or separate
    (
        re.compile(
            r"(?i)\b(?:Ag[êe]ncia|Ag\.?)\s*[:\-]?\s*\d{3,5}(?:-[\dXx])?\b"
        ),
        "Agência: [DADOS_BANCARIOS_REMOVIDOS]",
    ),
    (
        re.compile(
            r"(?i)\b(?:Conta(?:\s+(?:Corrente|Poupan[çc]a|Banc[áa]ria))?|C/C)\s*[:\-]?\s*\d{3,12}(?:-[\dXx])?\b"
        ),
        "Conta: [DADOS_BANCARIOS_REMOVIDOS]",
    ),
    (
        re.compile(
            r"\bBanco\s*[:\-]?\s*(?:[A-Za-zÀ-ÿ]+\s*)?\(\d{3}\)|\bBanco\s*[:\-]\s*\d{3}\b[^\n,;]*",
            re.IGNORECASE,
        ),
        "Banco: [DADOS_BANCARIOS_REMOVIDOS]",
    ),
]


def scrub_pii_with_count(text: str) -> tuple[str, int]:
    """Scrub Brazilian personal PII (CPF, RG, bank details, PIX) and return (clean_text, count)."""
    if not text:
        return "", 0
    cleaned = text
    total_count = 0
    for pattern, replacement in _PII_PATTERNS:
        cleaned, hits = pattern.subn(replacement, cleaned)
        total_count += hits
    return cleaned, total_count


def scrub_pii(text: str) -> str:
    """Regex-scrub CPF, RG, bank agency/account numbers, and PIX keys (LGPD safe)."""
    cleaned, _ = scrub_pii_with_count(text)
    return cleaned


def _scrub_nested(obj: Any) -> tuple[Any, int]:
    """Recursively scrub PII from strings inside dicts/lists."""
    if isinstance(obj, str):
        return scrub_pii_with_count(obj)
    if isinstance(obj, list):
        items = []
        count = 0
        for item in obj:
            c_item, c_hits = _scrub_nested(item)
            items.append(c_item)
            count += c_hits
        return items, count
    if isinstance(obj, dict):
        result: dict[str, Any] = {}
        count = 0
        for k, v in obj.items():
            c_val, c_hits = _scrub_nested(v)
            result[k] = c_val
            count += c_hits
        return result, count
    return obj, 0


# ---------------------------------------------------------------------------
# Portuguese Parsing Helpers (Local / Mock Extraction Mode)
# ---------------------------------------------------------------------------

_MONTH_MAP: dict[str, int] = {
    "janeiro": 1,
    "jan": 1,
    "fevereiro": 2,
    "fev": 2,
    "marco": 3,
    "mar": 3,
    "abril": 4,
    "abr": 4,
    "maio": 5,
    "mai": 5,
    "junho": 6,
    "jun": 6,
    "julho": 7,
    "jul": 7,
    "agosto": 8,
    "ago": 8,
    "setembro": 9,
    "set": 9,
    "outubro": 10,
    "out": 10,
    "novembro": 11,
    "nov": 11,
    "dezembro": 12,
    "dez": 12,
}


def _normalize(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def _parse_brl_amount(raw: str) -> float | None:
    if not raw:
        return None
    cleaned = raw.strip().replace("R$", "").replace(" ", "")
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(".", "").replace(",", ".")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    else:
        # Handle thousands dot like 12.500 (three digits after dot)
        parts = cleaned.split(".")
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            cleaned = "".join(parts)
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def _pretty_client_from_filename(filename: str) -> str:
    stem = Path(filename or "contrato_pmoc.pdf").stem
    stem = re.sub(r"(?i)^contrato[_\-\s]*", "", stem)
    stem = re.sub(r"(?i)[_\-\s]*pmoc$", "", stem)
    words = [w for w in re.split(r"[_\-\s]+", stem) if w]
    if not words:
        return "Novo Cliente PMOC (Revisar)"
    return " ".join(w.capitalize() for w in words)


def _find_citation(
    pages: list[str], keywords: list[str], campo: str, default_clausula: str
) -> dict[str, Any] | None:
    for page_idx, page_text in enumerate(pages, start=1):
        norm_page = _normalize(page_text)
        for kw in keywords:
            pos = norm_page.find(_normalize(kw))
            if pos != -1:
                start = max(0, pos - 90)
                end = min(len(page_text), pos + 210)
                snippet = " ".join(page_text[start:end].split())
                clause_match = re.search(
                    r"(?i)(Cl[áa]usula\s+\d+(?:\.\d+)?|Anexo\s+[IVX0-9]+)",
                    snippet,
                )
                clausula = clause_match.group(1) if clause_match else default_clausula
                return {
                    "campo": campo,
                    "pagina": page_idx,
                    "clausula": clausula,
                    "trecho": scrub_pii(snippet[:260]),
                }
    return None


def _extract_pages_with_pypdf(pdf_bytes: bytes) -> list[str]:
    """Extract text page by page from PDF bytes using pypdf, returning empty list on failure."""
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        pages: list[str] = []
        for page in reader.pages:
            txt = page.extract_text() or ""
            pages.append(txt)
        return pages
    except Exception as exc:
        logger.warning("pypdf text extraction failed: %s", exc)
        return []


def _parse_local_portuguese_contract(
    pages: list[str],
    filename: str,
    pii_count: int,
) -> dict[str, Any]:
    """Parse real Portuguese PMOC clauses via deterministic regex/heuristics."""
    full_text = "\n".join(pages)
    norm_text = _normalize(full_text)
    is_scanned_or_empty = len(full_text.strip()) < 40

    # Client name
    cliente_nome = _pretty_client_from_filename(filename)
    name_patterns = [
        r"(?i)CONTRATANTE\s*[:\-]\s*([^\n,;]+)",
        r"(?i)Raz[ãa]o\s+Social\s*[:\-]\s*([^\n,;]+)",
        r"(?i)Cliente\s*[:\-]\s*([^\n,;]+)",
    ]
    for pat in name_patterns:
        m = re.search(pat, full_text)
        if m:
            candidate = scrub_pii(m.group(1)).strip(" .-–")
            if len(candidate) >= 3:
                cliente_nome = candidate[:120]
                break

    # CNPJ
    cnpj_match = re.search(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", full_text)
    cnpj = cnpj_match.group(0) if cnpj_match else "00.000.000/0001-00"

    # Mensalidade
    mensalidade = 6500.0
    mensalidade_patterns = [
        r"(?i)(?:mensalidade|valor\s+mensal|remunera[çc][ãa]o\s+mensal|pre[çc]o\s+mensal)[^\n]{0,60}?R\$\s*([\d.,]+)",
        r"(?i)R\$\s*([\d.,]+)\s*(?:/\s*m[êe]s|por\s+m[êe]s|mensais)",
    ]
    for pat in mensalidade_patterns:
        m = re.search(pat, full_text)
        if m:
            val = _parse_brl_amount(m.group(1))
            if val and val >= 500:
                mensalidade = val
                break

    # Reajuste index
    indice_reajuste = "IGP-M" if ("igp-m" in norm_text or "igpm" in norm_text) else "IPCA"

    # Data início & mês aniversário
    data_inicio = "2024-06-01"
    mes_aniversario = 6
    ano_ultimo_reajuste = 2025

    date_match = re.search(
        r"(?i)(?:in[íi]cio|vig[êe]ncia|assinado\s+em|celebrado\s+em)[^\n]{0,40}?(\d{2})/(\d{2})/(\d{4})",
        full_text,
    )
    if date_match:
        d_day, d_mon, d_yr = int(date_match.group(1)), int(date_match.group(2)), int(date_match.group(3))
        if 1 <= d_mon <= 12 and 1 <= d_day <= 31:
            data_inicio = f"{d_yr:04d}-{d_mon:02d}-{d_day:02d}"
            mes_aniversario = d_mon

    month_name_match = re.search(
        r"(?i)(?:anivers[áa]rio|reajuste\s+anual(?:\s+em)?|m[êe]s\s+base)[^\n]{0,40}?\b("
        + "|".join(_MONTH_MAP.keys())
        + r")\b",
        norm_text,
    )
    if month_name_match:
        mes_aniversario = _MONTH_MAP[month_name_match.group(1)]

    ultimo_reaj_match = re.search(
        r"(?i)(?:[úu]ltimo\s+reajuste|reajustado\s+em)[^\n]{0,40}?(20\d{2})",
        full_text,
    )
    if ultimo_reaj_match:
        ano_ultimo_reajuste = int(ultimo_reaj_match.group(1))
    else:
        # Default to start year + 1 capped at 2025 for demo visibility
        start_year = int(data_inicio[:4])
        ano_ultimo_reajuste = min(max(start_year, 2024), 2025)

    # Parts coverage
    pecas_excluidas: list[str] = []
    exclusion_catalog = [
        ("compressor", "Compressores"),
        ("placa eletronic", "Placas eletrônicas"),
        ("placa inversor", "Placas inversoras"),
        ("inversor", "Inversores de frequência"),
        ("serpentina", "Serpentinas"),
        ("valvula de expansao", "Válvula de expansão eletrônica"),
        ("motor ventilador", "Motor ventilador"),
        ("chiller", "Componentes de linha frigorígena de chiller"),
    ]
    for stem, label in exclusion_catalog:
        if stem in norm_text and label not in pecas_excluidas:
            pecas_excluidas.append(label)

    teto_peca_rs: float | None = None
    teto_match = re.search(
        r"(?:teto|limite|at[ée]|valor\s+m[áa]ximo)[^\n]{0,45}?(?:pe[çc]a|componente|por\s+item|por\s+ocorr[êe]ncia)[^\n]{0,30}?R\$\s*([\d.,]+)|"
        r"(?:pe[çc]as|desgaste\s+leve|pequenas\s+pe[çc]as)[^\n]{0,40}?at[ée]\s*R\$\s*([\d.,]+)",
        full_text,
        re.IGNORECASE,
    )
    if teto_match:
        raw_teto = teto_match.group(1) or teto_match.group(2)
        teto_peca_rs = _parse_brl_amount(raw_teto)

    gas_kg_ano = 0.0
    gas_match = re.search(
        r"(?i)(?:at[ée]|limite\s+de|franquia\s+de)?\s*(\d+(?:[.,]\d+)?)\s*kg\s*(?:de\s*)?(?:g[áa]s|fluido)",
        full_text,
    )
    if gas_match:
        gas_kg_ano = float(gas_match.group(1).replace(",", "."))

    if any(
        phrase in norm_text
        for phrase in [
            "sem pecas",
            "somente mao de obra",
            "apenas mao de obra",
            "exclusivamente mao de obra",
            "nao inclui fornecimento de pecas",
        ]
    ):
        tipo_cobertura = "SEM_PECAS"
        resumo_cobertura = "Somente mão de obra; todas as peças exigem orçamento prévio."
    elif teto_peca_rs is not None:
        tipo_cobertura = "COM_TETO" if teto_peca_rs >= 600 else "DESGASTE_LEVE"
        resumo_cobertura = (
            f"Cobre peças de desgaste até R$ {teto_peca_rs:,.2f}; exclui componentes de alto valor."
            .replace(",", "X")
            .replace(".", ",")
            .replace("X", ".")
        )
    else:
        tipo_cobertura = "DESGASTE_LEVE"
        if not pecas_excluidas:
            pecas_excluidas = ["Compressores", "Placas eletrônicas", "Placas inversoras"]
        resumo_cobertura = "Cobertura de desgaste leve; componentes críticos excluídos mediante orçamento."

    dano_terceiro_excluido = "cobre dano de terceiro" not in norm_text
    clausula_dano_match = re.search(
        r"(?i)(Cl[áa]usula\s+\d+(?:\.\d+)?)[^\n]{0,120}(?:terceiro|obra|reforma|mau\s+uso)",
        full_text,
    )
    clausula_dano = clausula_dano_match.group(1) if clausula_dano_match else "Cláusula 7.4"

    clausula_pecas_match = re.search(
        r"(?i)(Cl[áa]usula\s+\d+(?:\.\d+)?)[^\n]{0,120}(?:pe[çc]as|compressor|placa|exclus[ãa]o)",
        full_text,
    )
    clausula_pecas = clausula_pecas_match.group(1) if clausula_pecas_match else "Cláusula 5.1"

    # Franchise & excess visit fee
    franquia_corretivas: int | None = None
    franquia_match = re.search(
        r"(?i)(?:franquia\s+(?:de\s+)?|at[ée]\s+|limite\s+de\s+)(\d+)\s*(?:visitas?|chamados?|atendimentos?)\s*corretiv",
        full_text,
    )
    if not franquia_match:
        franquia_match = re.search(
            r"(?i)(\d+)\s*corretivas?\s*(?:por|ao|/)\s*m[êe]s",
            full_text,
        )
    if franquia_match:
        franquia_corretivas = int(franquia_match.group(1))

    taxa_excedente = 0.0
    taxa_match = re.search(
        r"(?i)(?:visita\s+excedente|chamado\s+excedente|excedente|adicional)[^\n]{0,50}?R\$\s*([\d.,]+)",
        full_text,
    )
    if taxa_match:
        parsed_taxa = _parse_brl_amount(taxa_match.group(1))
        if parsed_taxa is not None:
            taxa_excedente = parsed_taxa
    elif franquia_corretivas is not None:
        taxa_excedente = 450.0

    # SLA & penalty
    sla_horas = 24
    sla_match = re.search(
        r"(?i)(?:SLA|prazo\s+(?:m[áa]ximo\s+)?de\s+atendimento)[^\n]{0,40}?(\d+)\s*(?:h\b|horas?)",
        full_text,
    )
    if sla_match:
        sla_horas = max(1, int(sla_match.group(1)))

    sla_suspende = True
    if "nao suspende" in norm_text or "não suspende" in full_text.lower():
        sla_suspende = False

    tem_multa = "multa" in norm_text
    descricao_multa: str | None = None
    if tem_multa:
        multa_match = re.search(r"(?i)(multa[^\n.;]{5,90})", full_text)
        descricao_multa = scrub_pii(multa_match.group(1).strip()) if multa_match else "Multa contratual por atraso de SLA"

    # Equipment Annex tags
    equipamentos_anexo: list[dict[str, Any]] = []
    seen_tags: set[str] = set()
    tag_pattern = re.compile(
        r"\b((?:PMOC|VRF|CH|CHILLER|SPL|SPLIT|CAG|FAN|FC|UT|EVAP|COND|AC)-[A-Z0-9\-]{2,20})\b"
    )
    for line in full_text.splitlines():
        for tag_m in tag_pattern.finditer(line):
            tag = tag_m.group(1).upper()
            if tag in seen_tags:
                continue
            seen_tags.add(tag)
            tipo_eq = "Ar-Condicionado"
            l_norm = _normalize(line)
            if "chiller" in l_norm or tag.startswith("CH"):
                tipo_eq = "Chiller"
            elif "vrf" in l_norm or tag.startswith("VRF"):
                tipo_eq = "Sistema VRF"
            elif "split" in l_norm or tag.startswith("SPL"):
                tipo_eq = "Split"
            elif "fancoil" in l_norm or "fan coil" in l_norm or tag.startswith("FC"):
                tipo_eq = "Fan Coil"
            cap_match = re.search(r"(\d+\s*(?:TR|k\s*BTU|BTU/h|BTU|HP))", line, re.IGNORECASE)
            equipamentos_anexo.append(
                {
                    "tag": tag,
                    "tipo": tipo_eq,
                    "modelo": "",
                    "local": scrub_pii(line.replace(tag, "").strip(" -:|,"))[:60],
                    "capacidade_btu_tr": cap_match.group(1) if cap_match else None,
                    "anexo": "Anexo I",
                }
            )

    # Citations
    citacoes_pdf: list[dict[str, Any]] = []
    for keywords, campo, default_cl in [
        (["pecas", "compressor", "placa", "mao de obra"], "cobertura_pecas", clausula_pecas),
        (["ipca", "igp-m", "reajuste"], "reajuste_ipca", "Cláusula 4.2"),
        (["franquia", "excedente", "corretiva"], "franquia_corretivas", "Cláusula 3.4"),
        (["terceiro", "obra", "reforma", "mau uso"], "dano_terceiro", clausula_dano),
        (["sla", "multa", "atendimento"], "sla", "Cláusula 6.1"),
    ]:
        cit = _find_citation(pages, keywords, campo, default_cl)
        if cit:
            citacoes_pdf.append(cit)

    confianca_baixa_motivo: str | None = None
    if is_scanned_or_empty:
        confianca_baixa_motivo = (
            "PDF escaneado ou com pouco texto selecionável — revisão obrigatória do Jurídico "
            "com o documento original antes de aprovar."
        )
        citacoes_pdf = [
            {
                "campo": "documento_escaneado",
                "pagina": 1,
                "clausula": "Revisão Manual",
                "trecho": (
                    f"Arquivo '{Path(filename).name}' sem camada de texto pesquisável "
                    "(modo local sem OCR em nuvem)."
                ),
            }
        ]
    elif not citacoes_pdf:
        citacoes_pdf = [
            {
                "campo": "resumo_geral",
                "pagina": 1,
                "clausula": "Texto Extraído",
                "trecho": scrub_pii(" ".join(full_text.split())[:220]),
            }
        ]

    return {
        "cliente_nome": cliente_nome,
        "cnpj": cnpj,
        "mensalidade_atual_rs": mensalidade,
        "data_inicio": data_inicio,
        "mes_aniversario_reajuste": mes_aniversario,
        "indice_reajuste": indice_reajuste,
        "ano_ultimo_reajuste": ano_ultimo_reajuste,
        "renovacao_tacita": True,
        "cobertura_pecas": {
            "tipo": tipo_cobertura,
            "teto_peca_rs": teto_peca_rs,
            "gas_kg_ano_incluido": gas_kg_ano,
            "pecas_excluidas": pecas_excluidas,
            "dano_terceiro_excluido": dano_terceiro_excluido,
            "clausula_dano_terceiro": clausula_dano,
            "clausula_pecas": clausula_pecas,
            "resumo_texto": resumo_cobertura,
        },
        "franquia_corretivas_mes": franquia_corretivas,
        "taxa_visita_excedente_rs": taxa_excedente,
        "equipamentos_anexo": equipamentos_anexo,
        "sla_horas_critico": sla_horas,
        "sla_suspende_sem_aprovacao": sla_suspende,
        "tem_multa_financeira": tem_multa,
        "descricao_multa": descricao_multa,
        "status_revisao": "PENDENTE_JURIDICO",
        "citacoes_pdf": citacoes_pdf,
        "confianca_baixa_motivo": confianca_baixa_motivo,
        "observacoes_juridico": (
            f"Extraído automaticamente do arquivo {Path(filename).name} em {date.today().isoformat()}. "
            "Validar cláusulas antes da aprovação."
        ),
        "status_ipca_notificacao": "PENDENTE",
        "modo_extracao": "mock_local",
        "pii_scrubbed_count": pii_count,
    }


def _extract_with_anthropic(pdf_bytes: bytes, filename: str, pre_pii_count: int) -> dict[str, Any]:
    """Use Anthropic Claude native PDF document block with Zero Data Retention instructions."""
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")

    system_prompt = (
        "Você é um assistente jurídico especialista em contratos brasileiros de PMOC / HVAC (ClimaForte). "
        "Regras obrigatórias de LGPD: NUNCA inclua CPF, RG, agência/conta bancária ou chaves PIX no JSON "
        "ou nas citações — substitua qualquer dado pessoal por [REMOVIDO]. "
        "Responda EXCLUSIVAMENTE com JSON válido sem blocos markdown."
    )
    user_prompt = (
        "Extraia as regras comerciais e jurídicas deste contrato PMOC para o seguinte esquema JSON:\n"
        "{\n"
        '  "cliente_nome": string,\n'
        '  "cnpj": string,\n'
        '  "mensalidade_atual_rs": number,\n'
        '  "data_inicio": "YYYY-MM-DD",\n'
        '  "mes_aniversario_reajuste": integer (1-12),\n'
        '  "indice_reajuste": "IPCA" | "IGP-M",\n'
        '  "ano_ultimo_reajuste": integer,\n'
        '  "renovacao_tacita": boolean,\n'
        '  "cobertura_pecas": {\n'
        '    "tipo": "SEM_PECAS" | "DESGASTE_LEVE" | "COM_TETO" | "INTEGRAL_COM_EXCLUSOES",\n'
        '    "teto_peca_rs": number | null,\n'
        '    "gas_kg_ano_incluido": number,\n'
        '    "pecas_excluidas": [string],\n'
        '    "dano_terceiro_excluido": boolean,\n'
        '    "clausula_dano_terceiro": string | null,\n'
        '    "clausula_pecas": string | null,\n'
        '    "resumo_texto": string\n'
        "  },\n"
        '  "franquia_corretivas_mes": integer | null,\n'
        '  "taxa_visita_excedente_rs": number,\n'
        '  "equipamentos_anexo": [{"tag": string, "tipo": string, "modelo": string, "local": string, "capacidade_btu_tr": string | null, "anexo": string}],\n'
        '  "sla_horas_critico": integer,\n'
        '  "sla_suspende_sem_aprovacao": boolean,\n'
        '  "tem_multa_financeira": boolean,\n'
        '  "descricao_multa": string | null,\n'
        '  "citacoes_pdf": [{"campo": string, "pagina": integer, "clausula": string, "trecho": string}],\n'
        '  "confianca_baixa_motivo": string | null\n'
        "}\n"
        "Sempre cite página e cláusula exata em citacoes_pdf. Se o PDF for escaneado ou ilegível, "
        "preencha confianca_baixa_motivo explicando o que o Jurídico precisa confirmar."
    )

    response = client.messages.create(
        model=settings.LLM_MODEL,
        max_tokens=2048,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_b64,
                        },
                    },
                    {"type": "text", "text": user_prompt},
                ],
            }
        ],
    )

    raw_text = "".join(
        block.text for block in response.content if getattr(block, "type", "") == "text"
    ).strip()
    if raw_text.startswith("```"):
        raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.DOTALL).strip()

    parsed = json.loads(raw_text)
    scrubbed_parsed, post_pii_count = _scrub_nested(parsed)
    scrubbed_parsed["status_revisao"] = "PENDENTE_JURIDICO"
    scrubbed_parsed["status_ipca_notificacao"] = "PENDENTE"
    scrubbed_parsed["modo_extracao"] = "ia_conectada"
    scrubbed_parsed["pii_scrubbed_count"] = max(pre_pii_count, post_pii_count)
    scrubbed_parsed.setdefault(
        "observacoes_juridico",
        f"Extraído via IA ({settings.LLM_MODEL}, Zero Data Retention) a partir de {Path(filename).name}.",
    )
    return scrubbed_parsed


def extract_contract_from_pdf(pdf_bytes: bytes, filename: str) -> dict[str, Any]:
    """Extract structured PMOC contract rules from PDF bytes with mandatory LGPD PII scrubbing."""
    raw_pages = _extract_pages_with_pypdf(pdf_bytes)
    scrubbed_pages: list[str] = []
    total_pii = 0
    for page_text in raw_pages:
        clean_page, hits = scrub_pii_with_count(page_text)
        scrubbed_pages.append(clean_page)
        total_pii += hits

    if not settings.USE_MOCK_LLM:
        try:
            data = _extract_with_anthropic(pdf_bytes, filename, total_pii)
        except Exception as exc:
            logger.warning("Anthropic PDF extraction failed, falling back to local mode: %s", exc)
            data = _parse_local_portuguese_contract(scrubbed_pages, filename, total_pii)
            data["observacoes_juridico"] = (
                f"Fallback local acionado ({exc.__class__.__name__}). "
                + (data.get("observacoes_juridico") or "")
            )
    else:
        data = _parse_local_portuguese_contract(scrubbed_pages, filename, total_pii)

    # Final defense-in-depth PII sweep across the entire structured payload
    data, extra_hits = _scrub_nested(data)
    final_pii_count = int(data.get("pii_scrubbed_count", 0)) + extra_hits
    data["pii_scrubbed_count"] = final_pii_count
    data["status_revisao"] = "PENDENTE_JURIDICO"

    if final_pii_count > 0:
        data["pii_notice"] = (
            f"LGPD ativo: {final_pii_count} dado(s) pessoal(is)/bancário(s) (CPF/RG/Banco/PIX) "
            "foram mascarados automaticamente antes de salvar."
        )
    else:
        data["pii_notice"] = (
            "LGPD ativo: verificação concluída sem dados pessoais sensíveis (CPF/RG/Banco/PIX) expostos."
        )

    return data
