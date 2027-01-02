# Relatório Executivo de Validação — Piloto Guardião de Contratos PMOC (ClimaForte)

**Data de referência:** 01/01/2027  
**Escopo:** Auditoria contratual PMOC, recuperação de reajustes IPCA atrasados e sinalização de Ordens de Serviço (OS) faturáveis extras — **100% read-only sobre ERP** e **human-in-the-loop obrigatório**.

---

## 1. Resumo Executivo (Impacto de Negócio)

A ClimaForte fatura **R$ 2,8M/mês (R$ 33,6M/ano)** e cresceu 22% no último ano, mas sua margem líquida caiu de **11,5% para 4,8%**. A investigação ancorada na DRE isolou **R$ 83.999,51/mês (> R$ 1,0M/ano)** apenas na frente PMOC:

- **R$ 67.501,50/mês** em peças excluídas, danos de terceiros, equipamentos fora do Anexo e visitas além da franquia executadas sem faturamento extra.
- **R$ 16.498,01/mês** em **24 contratos com reajuste IPCA atrasado** (15 com 1 ciclo de 5,1% + 9 com 2 ciclos compostos de ~10,46%).

| Horizonte | Meta de Recuperação Mensal | Custo Operacional Estimado | Payback |
| --- | ---: | ---: | ---: |
| **30 dias (Piloto)** | **R$ 47.024,64/mês** (~55% extras + 60% IPCA) | R$ 600–1.200/mês (IA) • Infra OCI Always Free **R$ 0** | **< 1 semana** |
| **60 dias (Escala PMOC)** | **R$ 72.224,49/mês** (~85% extras + 90% IPCA) | R$ 600–1.200/mês | **< 1 semana** |

---

## 2. Restrições Reais Respeitadas no Desenho

1. **Zero escrita no TOTVS Protheus:** o sistema opera em modo estritamente *read-only* e entrega CSV/XLSX validados para faturamento controlado pela equipe financeira.
2. **WhatsApp comercial intacto (anti-banimento):** nenhum disparo automatizado; a equipe copia o texto pronto citando a cláusula contratual.
3. **Resiliência a PDFs escaneados (~35% da carteira):** contratos sem camada de texto ou com ruído OCR são sinalizados automaticamente (`ESCANEADO_SEM_TEXTO` / `OCR_RUIDOSO`) e travados em `PENDENTE_JURIDICO`.
4. **Regra de ouro (determinismo):** datas, vigência, IPCA composto, franquia mensal e validação de tags rodam **exclusivamente em Python determinístico** (`src/rules_engine.py`), nunca em LLM.
5. **LGPD & Zero Data Retention:** CPFs, RGs, contas bancárias e PIX são mascarados antes de persistência ou exposição operacional (`scrub_pii()`).

---

## 3. Resultados da Avaliação Automatizada (`evals/run_evals.py`)

Executado sobre o **Golden Dataset v1** (`evals/golden_dataset.json`: 4 cenários de PDFs sintéticos incl. escaneado e OCR ruidoso, 8 casos de IPCA/vigência e 14 OS reais/borda da operação ClimaForte):

| Métrica | v1 Baseline (Planilha Legada) | v2 Híbrido FDE (`src/`) |
| --- | ---: | ---: |
| Precisão (OS Faturável) | 0.0% | **100.0%** |
| Recall (OS Faturável) | 0.0% | **100.0%** |
| F1-Score (OS Faturável) | 0.0% | **100.0%** |
| Acurácia de Categoria (OS) | 42.9% | **100.0%** |
| Erro Médio Monetário (MAE R$) | R$ 1866.96 | **R$ 0.00** |
| IPCA Exato (ciclos + R$) | 12.5% | **100.0%** |
| Citação Verificável (`citacao_pagina` + `trecho_literal`) | 0.0% | **100.0%** |
| Detecção PDF Escaneado / OCR Ruidoso | 0.0% | **100.0%** |
| LGPD — Zero Vazamento de CPF | 25.0% | **100.0%** |

> **Nota de rigor metodológico:** os resultados de 100% acima referem-se ao **Golden Dataset sintético v1** (cenários conhecidos e controlados). Em produção com minutas inéditas de clientes grandes e carimbos/assinaturas manuscritas, a taxa de revisão humana será maior — por isso `status_revisao = PENDENTE_JURIDICO` é obrigatório.

---

## 4. Limitações Atuais do Modelo & Riscos Conhecidos

- **PDFs escaneados *image-only* no modo local:** sem `ANTHROPIC_API_KEY` (modo offline), o sistema **não** executa OCR neural em nuvem — detecta corretamente a ausência de texto e encaminha para revisão humana. Ativar Claude multimodal resolve a extração, mantendo revisão jurídica obrigatória.
- **Texto livre ambíguo de técnicos:** descrições excessivamente genéricas no Auvo (ex.: *"troca realizada, ok"*) não permitem classificar a peça sem código/SKU vinculado. O ganho pleno exige padronização mínima no encerramento da OS.
- **Tamanho da amostra de *evals*:** 14 OS / 8 IPCAs / 4 PDFs validam o núcleo lógico e regressões de código, mas o próximo passo de escala é expandir o Golden Dataset para **100+ contratos reais anonimizados** revisados pela Dra. Helena.
- **Aditivos contratuais sobrepostos:** a v1 avalia cada PDF individualmente; a reconciliação cronológica automática de *contrato-mãe + N aditivos* permanece como item da Fase 2.

---

## 5. Replicabilidade (MCP) & Roadmap

As 3 capacidades centrais foram empacotadas no servidor **MCP (`src/mcp_server.py`)**, permitindo plugar o mesmo motor em outras equipes, clientes ou assistentes (Claude Desktop / Cursor) sem reescrever a interface:

- `extract_contract_clauses(pdf_path)`
- `check_ipca_lag(contract_json, reference_date, annual_rate)`
- `audit_service_order(service_order_json, contract_json, visits_in_month)`

### Próximos Passos (Roadmap)
- **Fase 2 (Semanas 4–8):** Expandir Golden Dataset para 100+ documentos reais, adicionar reconciliação automática de aditivos e implementar a **Onda 2 — Orçamentista Blindado** (Vazamento #2: **R$ 58k/mês** em erosão de margem de obras).
- **Fase 3 (Semanas 9–14):** **Copiloto Técnico N2 (RAG sobre 350 manuais)** + triagem por foto via WhatsApp Business Cloud API oficial (Vazamento #3: **R$ 37k/mês** em revisitas de campo).
- **Hardening de Produção:** SSO/Microsoft Entra ID no painel, domínio próprio com TLS automático via Caddy e alerta de monitoramento em falhas de extração ou queda do container.
