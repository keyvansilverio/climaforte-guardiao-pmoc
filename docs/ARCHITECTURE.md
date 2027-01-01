# Arquitetura — Guardião de Contratos PMOC (ClimaForte)

## 1. Visão Geral

O **Guardião de Contratos PMOC** é um MVP web desenhado para estancar o vazamento recorrente de receita (~R$ 84.000/mês) na operação de manutenção HVAC da ClimaForte, atendendo quatro perfis operacionais:

- **Beto (CEO — Visão Executiva):** acompanhamento do vazamento mensal (peças/serviços fora de contrato + reajustes IPCA atrasados), projeção de recuperação em 30/60 dias e exportação executiva.
- **Vanessa (Atendimento — Consulta Rápida PMOC):** busca instantânea por cliente/CNPJ com semáforo de cobertura, franquia de visitas no mês, tags do Anexo e cópia rápida de mensagem para WhatsApp.
- **Dra. Helena (Jurídico — Fila de Aprovação):** revisão de contratos extraídos de PDF com citações de página/cláusula, alerta de baixa confiança para PDFs escaneados e aprovação humana obrigatória.
- **Lucas & Cláudia (Financeiro — Auditor de OS & Reajustes IPCA):** classificação de Ordens de Serviço (Auvo) com cobrança extra devida e painel de reajustes IPCA atrasados/próximos 30 dias.

```mermaid
flowchart LR
    UI["React + Vite + Tailwind SPA"] --> API["FastAPI Backend (Python 3.12)"]
    API --> DB["SQLite (SQLAlchemy 2.0)"]
    API --> L1["Camada 1: Motor Determinístico\n(Franquia, Anexo/Tags, IPCA)"]
    API --> L2["Camada 2: Análise de Texto & PDF\n(Claude API ZDR ou Mock Local PT-BR)"]
    API --> EXP["Exportadores Seguros\n(HTML/PDF, CSV BOM, Planilha .xlsx Offline)"]
    L2 -. "PII Scrubbing (LGPD)" .-> API
```

---

## 2. Motor Híbrido: Determinístico + IA (LLM)

A auditoria de Ordens de Serviço e o cálculo financeiro seguem uma arquitetura em **duas camadas** para garantir previsibilidade contábil e auditabilidade:

1. **Camada 1 — Regras Determinísticas (custo zero, 100% reproduzíveis):**
   - **Franquia mensal de corretivas:** conta visitas corretivas/emergenciais no mês (`visitas_mes_atual`) e compara com `franquia_corretivas_mes`. Quando excedida, aplica deterministicamente `taxa_visita_excedente_rs`.
   - **Verificação de Anexo/Tags:** valida se `tag_equipamento` consta em `equipamentos_anexo_json` quando o contrato limita a cobertura a máquinas listadas em anexo (ex.: Cláusula 3.2).
   - **Cálculo de IPCA composto:** calcula `ciclos_atrasados`, percentual acumulado `(1 + IPCA_ANNUAL_RATE)^ciclos - 1`, `novo_valor_sugerido_rs` e `perda_mensal_rs` contra a data de referência (`2027-01-01`).

2. **Camada 2 — Interpretação de Texto Livre & PDF:**
   - **Modo IA Conectada (`ANTHROPIC_API_KEY` configurada):** usa Claude (`claude-sonnet-4-5`) com leitura nativa de PDF em base64 (inclusive contratos escaneados) e extração estruturada com citações de cláusula e página.
   - **Modo Local / Mock (`USE_MOCK_LLM=True`):** quando a chave de API não está definida, executa extração local via `pypdf` + regras determinísticas em português (NLP heurístico) para identificar peças excluídas, dano de terceiro/obra, teto de peças e gerar mensagens prontas para WhatsApp — permitindo rodar e testar o MVP 100% offline.

---

## 3. Governança, LGPD e Regras de Operação Segura

- **LGPD & Zero Data Retention (ZDR):**
  - Antes de persistir trechos de contrato ou exibir dados ao Atendimento, o serviço `pdf_extractor.scrub_pii()` mascara automaticamente CPFs, RGs, dados bancários (agência/conta) e chaves PIX.
  - A flag `ZERO_DATA_RETENTION=True` sinaliza o uso exclusivo da API corporativa sem retenção para treinamento de modelos.
  - Nenhum dado pessoal sensível é exposto nas telas operacionais.
- **Regra Zero-Write no Protheus (ERP):**
  - O sistema **nunca** escreve, altera ou envia lançamentos diretamente ao TOTVS Protheus.
  - O fluxo financeiro gera planilhas/CSVs auditados (`UTF-8 BOM`) para revisão e faturamento controlado pela equipe de Lucas & Cláudia.
- **Regra Anti-Banimento no WhatsApp:**
  - Não há robô, disparo em massa ou integração não oficial com WhatsApp.
  - O sistema apenas monta um texto educado citando a cláusula contratual e oferece um botão **"Copiar texto para WhatsApp"** (human-in-the-loop), preservando 100% a conta comercial da ClimaForte.
- **Plano B Offline (Contingência Operacional):**
  - A qualquer momento, é possível baixar `Resumo_Cobertura_Aprovado.xlsx` (3 abas: `Cobertura_Aprovada`, `OS_Faturaveis_Extra`, `Reajustes_IPCA`) ou `.csv` para operação sem internet ou sem servidor.

---

## 4. Contrato REST API (OpenAPI)

| Método | Endpoint | Responsabilidade |
| --- | --- | --- |
| `GET` | `/api/health` | Healthcheck do serviço, status do SQLite e modo IA (`mock_local` / `ia_conectada`) |
| `GET` | `/api/dashboard/executive` | KPIs consolidados, breakdown por categoria e projeção 30d/60d (Beto) |
| `GET` | `/api/contracts` | Listagem de contratos com filtros `q` e `status` |
| `GET` | `/api/contracts/{contract_id}` | Detalhe de contrato com campos computados (IPCA, visitas no mês, semáforo) |
| `PATCH` | `/api/contracts/{contract_id}` | Edição de regras contratuais pela Dra. Helena (Jurídico) |
| `POST` | `/api/contracts/{contract_id}/approve` | Aprovação jurídica (`APROVADO_JURIDICO`) |
| `POST` | `/api/contracts/extract-pdf` | Upload de PDF, scrubbing LGPD e extração estruturada (`PENDENTE_JURIDICO`) |
| `GET` | `/api/lookup` | Consulta rápida PMOC por nome/CNPJ com semáforo e template WhatsApp (Vanessa) |
| `GET` | `/api/work-orders` | Listagem de OS auditadas (`only_billable`, `status`, `q`) |
| `POST` | `/api/work-orders` | Registro e auditoria imediata de nova OS (simulação ou entrada operacional) |
| `POST` | `/api/work-orders/audit` | Re-execução em lote da auditoria híbrida |
| `PATCH` | `/api/work-orders/{os_num}/status` | Atualização do funil de faturamento extra (`PENDENTE` → `FATURADO`) |
| `GET` | `/api/ipca/overdue` | Contratos com IPCA atrasado ou vencendo em 30 dias |
| `POST` | `/api/ipca/{contract_id}/mark-notified` | Marca cliente como notificado para reajuste IPCA |
| `GET` | `/api/exports/executive-report.html` | Relatório executivo imprimível (Save-as-PDF) |
| `GET` | `/api/exports/executive-report.csv` | Relatório executivo CSV (UTF-8 BOM) |
| `GET` | `/api/exports/offline-fallback.csv` | Plano B offline CSV (`Resumo_Cobertura_Aprovado.csv`) |
| `GET` | `/api/exports/offline-fallback.xlsx` | Plano B offline Excel estilizado (`Resumo_Cobertura_Aprovado.xlsx`) |
