"""Executive HTML/CSV and Offline Fallback (Plano B) CSV/XLSX exporters for ClimaForte."""

from __future__ import annotations

import csv
import html
import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.services.audit_engine import format_brl


def _get(obj: Any, key: str, default: Any = "") -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def generate_executive_report_html(
    dashboard: Any,
    contracts: list[Any],
    billable_os: list[Any],
    overdue_ipca: list[Any],
) -> str:
    """Generate a clean, PT-BR executive HTML report with @media print CSS for Beto (CEO)."""
    vazamento_total = float(_get(dashboard, "vazamento_mensal_total_rs", 0.0))
    pecas_fora = float(_get(dashboard, "pecas_servicos_fora_contrato_rs", 0.0))
    ipca_total = float(_get(dashboard, "ipca_atrasado_total_rs", 0.0))
    ipca_qtd = int(_get(dashboard, "ipca_contratos_atrasados_qtd", 0))
    aprov_pct = float(_get(dashboard, "aprovacao_juridica_pct", 0.0))
    rec_30d = float(_get(dashboard, "projecao_recuperacao_30d_rs", 0.0))
    rec_60d = float(_get(dashboard, "projecao_recuperacao_60d_rs", 0.0))
    data_ref = _esc(_get(dashboard, "data_referencia", "2027-01-01"))
    modo_label = _esc(_get(dashboard, "modo_ia_label", "Modo Local (Demonstração)"))

    os_rows = []
    for wo in billable_os[:25]:
        os_rows.append(
            "<tr>"
            f"<td><strong>{_esc(_get(wo, 'os_num'))}</strong></td>"
            f"<td>{_esc(_get(wo, 'cliente_nome'))}</td>"
            f"<td>{_esc(_get(wo, 'data_exec'))}</td>"
            f"<td>{_esc(_get(wo, 'motivo_resumido'))}</td>"
            f"<td>{_esc(_get(wo, 'clausula_referencia'))}</td>"
            f"<td class='num'>{_esc(format_brl(float(_get(wo, 'valor_estimado_faturavel_rs', 0.0))))}</td>"
            f"<td>{_esc(_get(wo, 'status_faturamento'))}</td>"
            "</tr>"
        )
    os_table_body = (
        "\n".join(os_rows)
        if os_rows
        else "<tr><td colspan='7'>Nenhuma OS extra pendente no período.</td></tr>"
    )

    ipca_rows = []
    for item in overdue_ipca:
        if _get(item, "status_ipca") != "ATRASADO":
            continue
        ipca_rows.append(
            "<tr>"
            f"<td><strong>{_esc(_get(item, 'contrato_id'))}</strong></td>"
            f"<td>{_esc(_get(item, 'cliente_nome'))}</td>"
            f"<td class='num'>{_esc(format_brl(float(_get(item, 'mensalidade_atual_rs', 0.0))))}</td>"
            f"<td class='center'>{_esc(_get(item, 'ciclos_atrasados'))} ciclo(s)</td>"
            f"<td class='num'>{float(_get(item, 'percentual_acumulado', 0.0)):.2f}%</td>"
            f"<td class='num'>{_esc(format_brl(float(_get(item, 'novo_valor_sugerido_rs', 0.0))))}</td>"
            f"<td class='num strong-green'>+{_esc(format_brl(float(_get(item, 'perda_mensal_rs', 0.0))))}</td>"
            "</tr>"
        )
    ipca_table_body = (
        "\n".join(ipca_rows)
        if ipca_rows
        else "<tr><td colspan='7'>Nenhum contrato com reajuste atrasado.</td></tr>"
    )

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Relatório Executivo — Guardião de Contratos PMOC (ClimaForte)</title>
  <style>
    :root {{
      --navy: #0f172a;
      --slate: #475569;
      --border: #e2e8f0;
      --emerald: #047857;
      --rose: #be123c;
      --bg: #f8fafc;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: var(--navy);
      background: #ffffff;
      margin: 0;
      padding: 28px;
      line-height: 1.45;
    }}
    .header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      border-bottom: 3px solid var(--navy);
      padding-bottom: 14px;
      margin-bottom: 24px;
    }}
    .header h1 {{ margin: 0; font-size: 22px; }}
    .header p {{ margin: 4px 0 0; color: var(--slate); font-size: 13px; }}
    .badge {{
      background: #e2e8f0;
      color: var(--navy);
      padding: 6px 10px;
      border-radius: 6px;
      font-size: 12px;
      font-weight: 600;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 14px;
      margin-bottom: 24px;
    }}
    .kpi {{
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 14px;
      background: var(--bg);
    }}
    .kpi-label {{ font-size: 12px; color: var(--slate); margin-bottom: 6px; }}
    .kpi-value {{ font-size: 21px; font-weight: 700; font-variant-numeric: tabular-nums; }}
    .kpi-sub {{ font-size: 11px; color: var(--slate); margin-top: 4px; }}
    .strong-green {{ color: var(--emerald); font-weight: 700; }}
    .strong-rose {{ color: var(--rose); font-weight: 700; }}
    h2 {{
      font-size: 16px;
      margin: 26px 0 10px;
      padding-bottom: 6px;
      border-bottom: 1px solid var(--border);
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 12px;
      margin-bottom: 18px;
    }}
    th, td {{
      border: 1px solid var(--border);
      padding: 8px 10px;
      text-align: left;
      vertical-align: top;
    }}
    th {{
      background: var(--navy);
      color: #ffffff;
      font-weight: 600;
    }}
    tr:nth-child(even) td {{ background: #f8fafc; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .center {{ text-align: center; }}
    .footer {{
      margin-top: 28px;
      padding-top: 12px;
      border-top: 1px solid var(--border);
      font-size: 11px;
      color: var(--slate);
      display: flex;
      justify-content: space-between;
    }}
    .print-bar {{
      margin-bottom: 18px;
      text-align: right;
    }}
    .print-btn {{
      background: var(--navy);
      color: #fff;
      border: none;
      padding: 8px 16px;
      border-radius: 6px;
      font-size: 13px;
      cursor: pointer;
    }}
    @media print {{
      body {{ padding: 0; }}
      .print-bar {{ display: none; }}
      .kpi-grid {{ grid-template-columns: repeat(4, 1fr); }}
      h2 {{ page-break-after: avoid; }}
      tr {{ page-break-inside: avoid; }}
    }}
  </style>
</head>
<body>
  <div class="print-bar">
    <button class="print-btn" onclick="window.print()">Imprimir / Salvar em PDF</button>
  </div>
  <div class="header">
    <div>
      <h1>Guardião de Contratos PMOC — Relatório Executivo</h1>
      <p>ClimaForte Climatização Industrial e Comercial • Carteira ativa: {len(contracts)} contratos • Referência: {data_ref}</p>
    </div>
    <span class="badge">{modo_label}</span>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">Receita Recuperável Identificada</div>
      <div class="kpi-value strong-rose">{_esc(format_brl(vazamento_total))}/mês</div>
      <div class="kpi-sub">Peças/Serviços extras + Reajustes IPCA</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Peças e Serviços Fora de Contrato</div>
      <div class="kpi-value">{_esc(format_brl(pecas_fora))}/mês</div>
      <div class="kpi-sub">{len(billable_os)} ordens de serviço elegíveis</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Reajustes IPCA Atrasados</div>
      <div class="kpi-value strong-green">{_esc(format_brl(ipca_total))}/mês</div>
      <div class="kpi-sub">{ipca_qtd} contratos fora da data-base</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">Projeção de Recuperação (60 dias)</div>
      <div class="kpi-value strong-green">{_esc(format_brl(rec_60d))}/mês</div>
      <div class="kpi-sub">30 dias: {_esc(format_brl(rec_30d))}/mês • Jurídico: {aprov_pct:.1f}%</div>
    </div>
  </div>

  <h2>1. Ordens de Serviço Elegíveis para Faturamento Extra</h2>
  <table>
    <thead>
      <tr>
        <th>OS</th>
        <th>Cliente</th>
        <th>Data</th>
        <th>Motivo Identificado</th>
        <th>Cláusula</th>
        <th class="num">Valor Estimado</th>
        <th>Status</th>
      </tr>
    </thead>
    <tbody>
      {os_table_body}
    </tbody>
  </table>

  <h2>2. Contratos com Reajuste IPCA Atrasado ({ipca_qtd} contratos)</h2>
  <table>
    <thead>
      <tr>
        <th>Contrato</th>
        <th>Cliente</th>
        <th class="num">Mensalidade Atual</th>
        <th class="center">Atraso</th>
        <th class="num">IPCA Acum.</th>
        <th class="num">Novo Valor Sugerido</th>
        <th class="num">Ganho Mensal</th>
      </tr>
    </thead>
    <tbody>
      {ipca_table_body}
    </tbody>
  </table>

  <div class="footer">
    <span>Documento gerencial interno — ClimaForte (somente leitura sobre Protheus; dados pessoais LGPD mascarados).</span>
    <span>Gerado pelo Guardião de Contratos PMOC</span>
  </div>
</body>
</html>
"""


def generate_executive_report_csv(
    billable_os: list[Any],
    overdue_ipca: list[Any],
) -> bytes:
    """Generate UTF-8 with BOM CSV combining extra-billable OS and overdue IPCA adjustments."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Tipo_Oportunidade",
            "Referencia",
            "Cliente",
            "Categoria_ou_Atraso",
            "Clausula_ou_Indice",
            "Valor_Mensal_ou_Extra_RS",
            "Status",
            "Detalhe",
        ]
    )
    for wo in billable_os:
        writer.writerow(
            [
                "OS_EXTRA",
                _get(wo, "os_num"),
                _get(wo, "cliente_nome"),
                _get(wo, "categoria_motivo"),
                _get(wo, "clausula_referencia"),
                f"{float(_get(wo, 'valor_estimado_faturavel_rs', 0.0)):.2f}",
                _get(wo, "status_faturamento"),
                _get(wo, "motivo_resumido"),
            ]
        )
    for item in overdue_ipca:
        if _get(item, "status_ipca") != "ATRASADO":
            continue
        writer.writerow(
            [
                "REAJUSTE_IPCA",
                _get(item, "contrato_id"),
                _get(item, "cliente_nome"),
                f"{_get(item, 'ciclos_atrasados')} ciclo(s)",
                f"{_get(item, 'indice_reajuste')} ({float(_get(item, 'percentual_acumulado', 0.0)):.2f}%)",
                f"{float(_get(item, 'perda_mensal_rs', 0.0)):.2f}",
                _get(item, "status_ipca_notificacao"),
                f"De {format_brl(float(_get(item, 'mensalidade_atual_rs', 0.0)))} para "
                f"{format_brl(float(_get(item, 'novo_valor_sugerido_rs', 0.0)))}",
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


def generate_offline_fallback_csv(contracts: list[Any]) -> bytes:
    """Generate Resumo_Cobertura_Aprovado.csv (Plano B offline for Vanessa & Lucas)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Contrato_ID",
            "Cliente",
            "CNPJ",
            "Status_Juridico",
            "Semaforo",
            "Tipo_Cobertura_Pecas",
            "Teto_Peca_RS",
            "Pecas_Excluidas",
            "Dano_Terceiro_Excluido",
            "Franquia_Corretivas_Mes",
            "Visitas_Mes_Atual",
            "Taxa_Visita_Excedente_RS",
            "SLA_Horas_Critico",
            "Tags_Equipamentos_Anexo",
            "Mensalidade_Atual_RS",
            "Status_IPCA",
        ]
    )
    for c in contracts:
        cobertura = _get(c, "cobertura_pecas", None) or _get(c, "cobertura_pecas_json", {})
        if hasattr(cobertura, "model_dump"):
            cobertura = cobertura.model_dump()
        equipamentos = _get(c, "equipamentos_anexo", None) or _get(c, "equipamentos_anexo_json", [])
        tags = []
        for eq in equipamentos or []:
            tag = eq.tag if hasattr(eq, "tag") else eq.get("tag", "")
            if tag:
                tags.append(tag)
        writer.writerow(
            [
                _get(c, "contrato_id"),
                _get(c, "cliente_nome"),
                _get(c, "cnpj"),
                _get(c, "status_revisao"),
                _get(c, "semaforo_cobertura", ""),
                cobertura.get("tipo", ""),
                "" if cobertura.get("teto_peca_rs") is None else f"{float(cobertura['teto_peca_rs']):.2f}",
                " | ".join(cobertura.get("pecas_excluidas") or []),
                "SIM" if cobertura.get("dano_terceiro_excluido", True) else "NAO",
                "" if _get(c, "franquia_corretivas_mes") is None else _get(c, "franquia_corretivas_mes"),
                _get(c, "visitas_mes_atual", 0),
                f"{float(_get(c, 'taxa_visita_excedente_rs', 0.0)):.2f}",
                _get(c, "sla_horas_critico", 24),
                " | ".join(tags),
                f"{float(_get(c, 'mensalidade_atual_rs', 0.0)):.2f}",
                _get(c, "ipca_status", ""),
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


def _style_worksheet(ws: Any, headers: list[str], currency_cols: set[int] | None = None) -> None:
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="0F172A")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    thin_side = Side(style="thin", color="CBD5E1")
    border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 26

    # Body styling helper returned via post-pass below
    ws._currency_cols = currency_cols or set()
    ws._body_font = body_font
    ws._zebra_fill = zebra_fill
    ws._border = border


def _finalize_worksheet(ws: Any) -> None:
    currency_cols = getattr(ws, "_currency_cols", set())
    body_font = getattr(ws, "_body_font", Font(name="Calibri", size=10))
    zebra_fill = getattr(ws, "_zebra_fill", None)
    border = getattr(ws, "_border", None)

    for row_idx in range(2, ws.max_row + 1):
        for col_idx in range(1, ws.max_column + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = body_font
            if border:
                cell.border = border
            if zebra_fill and row_idx % 2 == 0:
                cell.fill = zebra_fill
            if col_idx in currency_cols:
                cell.number_format = 'R$ #,##0.00'
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(vertical="center", wrap_text=True)

    for col_idx in range(1, ws.max_column + 1):
        col_letter = get_column_letter(col_idx)
        max_len = 12
        for row_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is not None:
                max_len = max(max_len, min(46, len(str(val)) + 3))
        ws.column_dimensions[col_letter].width = max_len


def generate_offline_fallback_xlsx(
    contracts: list[Any],
    billable_os: list[Any],
    overdue_ipca: list[Any],
) -> bytes:
    """Generate styled openpyxl workbook (Resumo_Cobertura_Aprovado.xlsx) with 3 sheets."""
    wb = Workbook()

    # Sheet 1: Cobertura_Aprovada
    ws_cov = wb.active
    ws_cov.title = "Cobertura_Aprovada"
    _style_worksheet(
        ws_cov,
        [
            "Contrato ID",
            "Cliente",
            "CNPJ",
            "Status Jurídico",
            "Semáforo",
            "Cobertura Peças",
            "Teto Peça (R$)",
            "Peças Excluídas",
            "Franquia/Mês",
            "Visitas Mês Atual",
            "Taxa Excedente (R$)",
            "SLA Crítico (h)",
            "Tags Anexo",
            "Mensalidade (R$)",
        ],
        currency_cols={7, 11, 14},
    )
    for c in contracts:
        cobertura = _get(c, "cobertura_pecas", None) or _get(c, "cobertura_pecas_json", {})
        if hasattr(cobertura, "model_dump"):
            cobertura = cobertura.model_dump()
        equipamentos = _get(c, "equipamentos_anexo", None) or _get(c, "equipamentos_anexo_json", [])
        tags = [
            eq.tag if hasattr(eq, "tag") else eq.get("tag", "")
            for eq in (equipamentos or [])
        ]
        ws_cov.append(
            [
                _get(c, "contrato_id"),
                _get(c, "cliente_nome"),
                _get(c, "cnpj"),
                _get(c, "status_revisao"),
                _get(c, "semaforo_cobertura", ""),
                cobertura.get("tipo", ""),
                float(cobertura["teto_peca_rs"]) if cobertura.get("teto_peca_rs") is not None else None,
                ", ".join(cobertura.get("pecas_excluidas") or []),
                _get(c, "franquia_corretivas_mes"),
                int(_get(c, "visitas_mes_atual", 0)),
                float(_get(c, "taxa_visita_excedente_rs", 0.0)),
                int(_get(c, "sla_horas_critico", 24)),
                ", ".join(t for t in tags if t),
                float(_get(c, "mensalidade_atual_rs", 0.0)),
            ]
        )
    _finalize_worksheet(ws_cov)

    # Sheet 2: OS_Faturaveis_Extra
    ws_os = wb.create_sheet(title="OS_Faturaveis_Extra")
    _style_worksheet(
        ws_os,
        [
            "OS",
            "Contrato ID",
            "Cliente",
            "Data Execução",
            "Tag Equipamento",
            "Categoria",
            "Cláusula",
            "Custo Peça (R$)",
            "Valor Faturável Est. (R$)",
            "Status Faturamento",
            "Motivo Resumido",
        ],
        currency_cols={8, 9},
    )
    for wo in billable_os:
        ws_os.append(
            [
                _get(wo, "os_num"),
                _get(wo, "contract_id"),
                _get(wo, "cliente_nome"),
                _get(wo, "data_exec"),
                _get(wo, "tag_equipamento") or "",
                _get(wo, "categoria_motivo") or "",
                _get(wo, "clausula_referencia") or "",
                float(_get(wo, "peca_custo_est_rs", 0.0)),
                float(_get(wo, "valor_estimado_faturavel_rs", 0.0)),
                _get(wo, "status_faturamento"),
                _get(wo, "motivo_resumido") or "",
            ]
        )
    _finalize_worksheet(ws_os)

    # Sheet 3: Reajustes_IPCA
    ws_ipca = wb.create_sheet(title="Reajustes_IPCA")
    _style_worksheet(
        ws_ipca,
        [
            "Contrato ID",
            "Cliente",
            "CNPJ",
            "Índice",
            "Mês Aniversário",
            "Último Reajuste",
            "Ciclos Atrasados",
            "IPCA Acum. (%)",
            "Mensalidade Atual (R$)",
            "Novo Valor Sugerido (R$)",
            "Ganho Mensal (R$)",
            "Status IPCA",
            "Notificação",
        ],
        currency_cols={9, 10, 11},
    )
    for item in overdue_ipca:
        ws_ipca.append(
            [
                _get(item, "contrato_id"),
                _get(item, "cliente_nome"),
                _get(item, "cnpj"),
                _get(item, "indice_reajuste"),
                int(_get(item, "mes_aniversario_reajuste", 1)),
                int(_get(item, "ano_ultimo_reajuste", 2025)),
                int(_get(item, "ciclos_atrasados", 0)),
                float(_get(item, "percentual_acumulado", 0.0)),
                float(_get(item, "mensalidade_atual_rs", 0.0)),
                float(_get(item, "novo_valor_sugerido_rs", 0.0)),
                float(_get(item, "perda_mensal_rs", 0.0)),
                _get(item, "status_ipca"),
                _get(item, "status_ipca_notificacao"),
            ]
        )
    _finalize_worksheet(ws_ipca)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
