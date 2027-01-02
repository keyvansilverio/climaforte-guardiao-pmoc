# Guardião de Contratos PMOC — ClimaForte Engenharia

> **MVP Full-Stack de IA Aplicada (Forward Deployed Engineering)** para auditoria contratual e proteção de receita em operações B2B de climatização comercial/industrial (HVAC/PMOC). Projetado para estancar **~R$ 84.000/mês (> R$ 1 milhão/ano)** em vazamento recorrente de margem — com **payback < 1 semana**, **zero escrita no ERP TOTVS Protheus**, **zero risco de banimento no WhatsApp** e **custo de infraestrutura R$ 0 na Oracle Cloud Always Free**.

[![CI — Guardião PMOC](https://github.com/keyvansilverio/climaforte-guardiao-pmoc/actions/workflows/ci.yml/badge.svg)](https://github.com/keyvansilverio/climaforte-guardiao-pmoc/actions/workflows/ci.yml)

---

## Sumário

1. [Contexto de Negócio & Estudo de Caso](#1-contexto-de-negócio--estudo-de-caso)
2. [Arquitetura do Sistema (Diagramas)](#2-arquitetura-do-sistema-diagramas)
3. [As 4 Visões do Dashboard](#3-as-4-visões-do-dashboard)
4. [Stack Tecnológica & Estrutura do Repositório](#4-stack-tecnológica--estrutura-do-repositório)
5. [Referência da API REST (OpenAPI)](#5-referência-da-api-rest-openapi)
6. [Como Rodar Localmente (Docker e Nativo)](#6-como-rodar-localmente-docker-e-nativo)
7. [Modo Local (Mock) vs. Modo IA Conectada (Zero Data Retention)](#7-modo-local-mock-vs-modo-ia-conectada-zero-data-retention)
8. [Deploy na Oracle Cloud Always Free (Terraform + Caddy)](#8-deploy-na-oracle-cloud-always-free-terraform--caddy)
9. [Testes Automatizados & CI/CD](#9-testes-automatizados--cicd)
10. [Governança, Segurança & LGPD](#10-governança-segurança--lgpd)

---

## 1. Contexto de Negócio & Estudo de Caso

A **ClimaForte Engenharia & Climatização Ltda.** (faturamento de **R$ 2,8M/mês** | **R$ 33,6M/ano**, 78 funcionários, 185 contratos ativos de PMOC) cresceu 22% em um ano, mas viu sua margem líquida cair de **11,5% para 4,8%** (~R$ 188k/mês evaporados). Um diagnóstico inter-áreas reconciliado com a DRE desmontou pistas falsas (Marketing, cobre e "corpo mole") e mapeou **R$ 179k/mês** em vazamentos reais — liderados pela linha de contratos PMOC:

| Frente do Vazamento #1 (MVP) | Perda Mensal Mapeada | Impacto Anual | Causa Raiz Operacional |
| --- | ---: | ---: | --- |
| **Peças, serviços e visitas fora de contrato** | **R$ 67.501,50/mês** | R$ 810.018/ano | Regras de cobertura presas em 275 PDFs no SharePoint (35% escaneados); Atendimento usa planilha estática ("Sim/Não") e abre OS como `Contrato PMOC`; Faturamento não cobra sem aprovação prévia. |
| **Reajustes de IPCA atrasados (24 contratos)** | **R$ 16.498,01/mês** | R$ 197.976/ano | 15 contratos com 1 ciclo atrasado (5,1%) + 9 contratos com 2 ciclos compostos (~10,46%) renovaram tacitamente sem alerta do Jurídico ao Financeiro. |
| **Total atacado pelo MVP** | **R$ 83.999,51/mês** | **R$ 1.007.994/ano** | **Meta 30 dias:** ~R$ 47k–50k/mês recuperados • **Meta 60 dias:** ~R$ 72k–76k/mês • **Payback:** < 1 semana. |

### Framework FDE Aplicado (Restrições Reais & Navalha de Occam)
- **~35% de PDFs escaneados / baixa qualidade:** fallback automático (`OCR_RUIDOSO` / `ESCANEADO_SEM_TEXTO`) com `confianca_baixa_motivo` e trava `PENDENTE_JURIDICO`.
- **ERP / banco 100% *read-only*:** zero escrita direta no TOTVS Protheus; entrega CSV/XLSX validados para decisão humana.
- **Cálculos 100% determinísticos em Python (`src/rules_engine.py`):** datas, vigência, IPCA composto, franquia e tags nunca são delegados ao LLM.
- **Structured Outputs com citação verificável:** `ContractExtractionSchema` exige `citacao_pagina` (>= 1) e `trecho_literal` em cada cláusula extraída.
- **Replicável via MCP (`src/mcp_server.py`):** as 3 capacidades centrais são expostas via **Model Context Protocol** para reuso em qualquer cliente/assistente.

### Avaliação Automatizada — Evals v1 vs. v2 (`evals/run_evals.py`)

Executado sobre o **Golden Dataset v1** ([`evals/golden_dataset.json`](evals/golden_dataset.json): 4 PDFs sintéticos incl. escaneado e OCR ruidoso, 8 casos de IPCA/vigência e 14 OS reais/borda). Relatório executivo completo e limitações em [`reports/exec_summary.md`](reports/exec_summary.md).

| Métrica | v1 Baseline (Planilha Legada) | v2 Híbrido FDE (`src/`) |
| --- | ---: | ---: |
| Precisão / Recall / F1 (OS Faturável) | 0.0% / 0.0% / 0.0% | **100.0% / 100.0% / 100.0%** |
| Acurácia de Categoria (OS) | 42.9% | **100.0%** |
| Erro Médio Monetário (MAE R$) | R$ 1866.96 | **R$ 0.00** |
| IPCA Exato (ciclos + R$) | 12.5% | **100.0%** |
| Citação Verificável (`citacao_pagina` + `trecho_literal`) | 0.0% | **100.0%** |
| Detecção PDF Escaneado / OCR Ruidoso | 0.0% | **100.0%** |
| LGPD — Zero Vazamento de CPF | 25.0% | **100.0%** |

> *Rigor metodológico:* métricas aferidas no **Golden Dataset sintético v1**. Em produção com minutas inéditas, a revisão humana jurídica (`PENDENTE_JURIDICO`) permanece obrigatória.

### Replicabilidade via Servidor MCP (`src/mcp_server.py`)

```bash
# Executar servidor MCP (stdio) expondo as 3 tools reutilizáveis
backend/.venv/bin/python -m src.mcp_server
```
Tools expostas: `extract_contract_clauses(pdf_path)`, `check_ipca_lag(contract_json, reference_date, annual_rate)` e `audit_service_order(service_order_json, contract_json, visits_in_month)`.

---

## 2. Arquitetura do Sistema (Diagramas)

### 2.1. Arquitetura End-to-End & Fluxo de Dados

```mermaid
flowchart LR
    subgraph FONTES["Fontes Operacionais (Somente Leitura)"]
        SP["SharePoint Jurídico\n(PDFs nativos + escaneados)"]
        AUVO["Ordens de Serviço Auvo\n(Texto livre de campo)"]
    end

    subgraph CORE["Guardião de Contratos PMOC (Container Único)"]
        EXT["Extrator de PDF\n(Claude API ZDR ou pypdf Mock)\n+ Scrubbing PII (LGPD)"]
        DB[("SQLite\n(SQLAlchemy 2.0)\nContratos + OS")]
        AUD["Motor Híbrido de Auditoria\nCamada 1: Regras Determinísticas\nCamada 2: Análise de Texto Livre"]
        EXP["Exportadores\nHTML/PDF • CSV BOM • XLSX Offline"]
        API["FastAPI REST API\n+ Static SPA Server (:8000)"]
    end

    subgraph USUARIOS["4 Perfis de Uso (Zero Atrito)"]
        BETO["Beto (CEO)\nVisão Executiva & KPIs"]
        VANESSA["Vanessa (Atendimento)\nConsulta 3s + Copiar WhatsApp"]
        HELENA["Dra. Helena (Jurídico)\nValidação Humana & Citações"]
        FIN["Lucas & Cláudia (Financeiro)\nFila Faturável & 24 IPCAs"]
    end

    subgraph LEGADO["Sistemas Legados Intactos"]
        PROTHEUS["TOTVS Protheus\n(ZERO escrita direta)"]
        WPP["WhatsApp Comercial\n(Human-in-the-loop — Zero bot)"]
    end

    SP --> EXT
    EXT -->|"status: PENDENTE_JURIDICO"| DB
    AUVO --> AUD
    DB <--> AUD
    DB <--> API
    AUD --> API
    API --> EXP

    API --> BETO
    API --> VANESSA
    API <-->|"Aprovar / Ajustar"| HELENA
    API --> FIN

    VANESSA -. "Copiar mensagem pronta" .-> WPP
    EXP -. "CSV / XLSX validado" .-> PROTHEUS
```

### 2.2. Motor Híbrido de Auditoria (Determinístico + IA)

O núcleo de decisão separa estritamente **regras matemáticas/contratuais** (custo zero, zero alucinação, 100% reproduzível) da **interpretação de texto não estruturado**:

```mermaid
flowchart TD
    IN["Nova OS / Lote Auvo"] --> C0{"Tipo OS = RETORNO\ne Peça = R$ 0?"}
    C0 -->|Sim| COV0["Não Faturável\n(Visita de retorno sem custo extra)"]
    C0 -->|Não| L1["CAMADA 1 — Regras Determinísticas (Custo R$ 0)"]

    L1 --> R1{"Visitas corretivas mês\n> Franquia contratual?"}
    R1 -->|Sim| F1["Flag: FRANQUIA_EXCEDIDA\n+ Taxa visita excedente"]
    R1 -->|Não| R2{"Tag equipamento fora\ndo Anexo contratual?"}
    F1 --> R2
    R2 -->|Sim| F2["Flag: EQUIPAMENTO_FORA_ANEXO\n(Cláusula 3.2 — avulso + aditivo)"]
    R2 -->|Não| L2["CAMADA 2 — Análise de Texto Livre\n(Claude ZDR ou NLP PT-BR Local)"]
    F2 --> L2

    L2 --> D1{"Peça excluída / Dano de terceiro /\nGás > limite / Valor > teto?"}
    D1 -->|Sim| BILL["OS FATURÁVEL EXTRA\n• Calcula valor estimado (markup 1,35x + taxa)\n• Cita página e cláusula exata\n• Gera texto pronto p/ WhatsApp"]
    D1 -->|Não| CHECK{"Algum alerta na\nCamada 1?"}
    CHECK -->|Sim| BILL
    CHECK -->|Não| OK["COBERTO PELO CONTRATO\n(R$ 0 extra)"]
```

### 2.3. Topologia de Infraestrutura — Oracle Cloud Always Free (OCI)

```mermaid
flowchart TB
    USER["Navegador Desktop / Mobile\n(Beto, Vanessa, Dra. Helena, Financeiro)"]
    ADMIN["SSH Administrativo\n(Somente IP Fixo /32)"]

    subgraph OCI["Oracle Cloud Infrastructure — Always Free (R$ 0/mês)"]
        IGW["Internet Gateway"]
        subgraph VCN["VCN 10.0.0.0/16 — Public Subnet 10.0.1.0/24"]
            SL["Security List (Firewall OCI)\nLIBERA APENAS:\n• TCP 22 (ssh_allowed_cidr)\n• TCP 80 (HTTP / ACME)\n• TCP 443 (HTTPS)"]
            subgraph VM["VM Ubuntu 24.04 LTS\nVM.Standard.A1.Flex (2 OCPU / 12 GB ARM)\nou VM.Standard.E2.1.Micro (AMD x86)"]
                FW["iptables-persistent (22/80/443)"]
                CADDY["Caddy Reverse Proxy (:80 / :443)\n• TLS automático Let's Encrypt\n• HSTS, X-Frame-Options, nosniff\n• Limite upload 25 MB"]
                subgraph DOCKER["Docker Compose (127.0.0.1:8000)"]
                    APP["Container Multi-Stage (appuser não-root)\nReact SPA + FastAPI + Uvicorn\nHEALTHCHECK /api/health"]
                    VOL[("Volume Docker\nguardiao_pmoc.db")]
                end
                CRON["Cron Diário 03:00 UTC\nSQLite Hot Backup (.db.gz)\nRetenção 14 dias"]
            end
        end
    end

    CLAUDE["Anthropic Claude API\n(Opcional — Zero Data Retention)"]

    USER -->|"HTTPS 443 / HTTP 80"| IGW
    ADMIN -->|"SSH 22"| IGW
    IGW --> SL --> FW --> CADDY
    CADDY -->|"Proxy loopback 127.0.0.1:8000"| APP
    APP <--> VOL
    CRON -->|"sqlite3.backup()"| VOL
    APP -. "HTTPS saída (opcional)" .-> CLAUDE
```

---

## 3. As 4 Visões do Dashboard

| Tela | Persona | Objetivo & Recursos Principais |
| --- | --- | --- |
| **1. Visão Executiva** | **Beto** (CEO) | KPIs em português simples (vazamento mensal total, peças/serviços extras, 24 IPCAs atrasados, % aprovação jurídica, projeção 30d/60d), gráficos Recharts (projeção de caixa + breakdown por motivo), selo `Modo Local (Mock)` / `IA Conectada` e download em 1 clique (**Relatório Executivo HTML/PDF**, **CSV** e **Planilha Offline `.xlsx`**). |
| **2. Consulta Rápida PMOC** | **Vanessa** (Atendimento) | Busca instantânea por cliente ou CNPJ (< 3s) + atalhos dos 6 clientes-chave, **Semáforo de Cobertura** (🟢 Coberto / 🟡 Atenção / 🔴 Fora de Cobertura ou Franquia Estourada), medidor visual de **Franquia de Visitas no Mês** (ex.: `5 / 3`), tags vermelhas de peças excluídas, tabela de equipamentos do Anexo e botão **"Copiar texto de orçamento para WhatsApp"**. |
| **3. Fila Jurídica** | **Dra. Helena** (Jurídico) | Abas `Pendentes` / `Aprovados` / `Todos`, upload *drag-and-drop* de contrato PDF com mascaramento automático de PII (LGPD), citações destacadas de página e cláusula original, alerta de baixa confiança para PDFs escaneados, botão **Aprovar Contrato** e drawer **Ajustar Regras** inline. |
| **4. Auditor de OS & IPCA** | **Lucas & Cláudia** (Financeiro) | **Sub-aba OS (Auvo):** fila filtrável de OS faturáveis extras, mudança de status (`Pendente` → `Orçamento Enviado` → `Aprovado Cliente` → `Faturado`), re-auditoria em lote, cópia de texto WhatsApp e modal **Simular Nova OS**. **Sub-aba Reajustes IPCA:** lista dos 24 contratos atrasados + vencimentos em 30 dias com cálculo composto (1 ou 2 ciclos), ganho mensal e botão **Marcar Notificado**. |

---

## 4. Stack Tecnológica & Estrutura do Repositório

- **Núcleo FDE Reutilizável (`src/`):** Python 3.12, Pydantic v2 (JSON Schema estrito), Anthropic SDK (ZDR), `pypdf`, **MCP (`FastMCP`)**
- **Backend & Web:** FastAPI, Uvicorn, SQLAlchemy 2.0, SQLite, `openpyxl`, React 18, Vite, Tailwind CSS v3, Recharts
- **Evals, Qualidade & CI:** `evals/run_evals.py` (CLI + `pytest`), `httpx`, `ruff`, GitHub Actions (4 jobs: backend+evals, frontend, terraform, docker)
- **Container & Cloud:** Docker multi-stage (ARM64 + AMD64), Docker Compose, Terraform (`oracle/oci ~> 6.0`), Caddy 2, `iptables-persistent`

```text
climaforte-guardiao-pmoc/
├── src/                               # Núcleo FDE enxuto (Single Source of Truth — zero coupling de web/DB)
│   ├── extractor.py                   # PDF/OCR fallback + Structured Outputs + citação literal + scrub_pii()
│   ├── rules_engine.py                # Motor 100% determinístico (datas, vigência, IPCA, franquia, exclusões)
│   └── mcp_server.py                  # Servidor MCP (3 tools read-only p/ reuso sem reescrever UI)
├── data/
│   ├── synthetic/                     # PDFs sintéticos (nativos, OCR ruidoso e escaneado sem texto)
│   └── samples/                       # CSVs de amostra + PDFs originais do piloto
├── evals/
│   ├── golden_dataset.json            # Golden Dataset (PDFs + IPCA/vigência + OS reais/borda)
│   └── run_evals.py                   # Runner CLI + pytest comparando v1 Baseline vs v2 Híbrido FDE
├── reports/
│   └── exec_summary.md                # Relatório executivo do piloto, limitações e roadmap
├── backend/
│   ├── app/
│   │   ├── main.py                    # 18 endpoints REST + SPA static server
│   │   ├── config.py / database.py / schemas.py / seed_data.py
│   │   └── services/                  # Adaptadores finos p/ src/ + exporters.py (HTML/CSV/XLSX)
│   └── tests/                         # Testes unitários e de integração FastAPI
├── frontend/                          # Dashboard responsivo (4 visões: Beto, Vanessa, Dra. Helena, Financeiro)
├── infra/oracle-free-tier/            # Terraform OCI Always Free + Caddy + setup.sh (swap 2 GB + iptables)
├── .github/workflows/ci.yml           # Pipeline CI (ruff, pytest + evals, frontend build, terraform, docker)
├── Dockerfile                         # Build multi-stage ARM64/AMD64 (appuser não-root)
└── docker-compose.yml
```

---

## 5. Referência da API REST (OpenAPI)

Documentação interativa disponível em `/docs` (Swagger UI) e `/redoc`.

| Método | Endpoint | Descrição |
| --- | --- | --- |
| `GET` | `/api/health` | Status da aplicação, SQLite, modo IA (`mock_local` / `ia_conectada`) e contadores |
| `GET` | `/api/dashboard/executive` | KPIs consolidados do Beto, breakdown por categoria e projeção 30d/60d |
| `GET` | `/api/contracts?q=&status=` | Lista contratos PMOC com filtros de busca e status jurídico |
| `GET` | `/api/contracts/{contract_id}` | Detalhes completos + campos computados (visitas no mês, IPCA, semáforo) |
| `PATCH` | `/api/contracts/{contract_id}` | Atualização de regras contratuais pela Dra. Helena |
| `POST` | `/api/contracts/{contract_id}/approve` | Aprovação jurídica em 1 clique (`APROVADO_JURIDICO`) |
| `POST` | `/api/contracts/extract-pdf` | Upload multipart `.pdf` → extração + scrubbing PII → grava como `PENDENTE_JURIDICO` |
| `GET` | `/api/lookup?q=` | Consulta rápida da Vanessa (nome/CNPJ) com semáforo e texto WhatsApp |
| `GET` | `/api/work-orders?only_billable=&status=&q=` | Lista OS do Auvo auditadas com filtros |
| `POST` | `/api/work-orders` | Cria/simula uma nova OS e executa auditoria híbrida imediata |
| `POST` | `/api/work-orders/audit` | Re-executa auditoria híbrida em lote ou em uma OS específica |
| `PATCH` | `/api/work-orders/{os_num}/status` | Atualiza status de faturamento (`PENDENTE_ANALISE` → `FATURADO`) |
| `GET` | `/api/ipca/overdue` | Lista os 24 contratos atrasados + vencimentos dos próximos 30 dias |
| `POST` | `/api/ipca/{contract_id}/mark-notified` | Registra notificação de reajuste enviada ao cliente |
| `GET` | `/api/exports/executive-report.html` | Relatório Executivo HTML imprimível (`@media print` → PDF) |
| `GET` | `/api/exports/executive-report.csv` | Relatório Executivo em CSV UTF-8 BOM |
| `GET` | `/api/exports/offline-fallback.csv` | Plano B Offline — `Resumo_Cobertura_Aprovado.csv` |
| `GET` | `/api/exports/offline-fallback.xlsx` | Plano B Offline — `Resumo_Cobertura_Aprovado.xlsx` (3 abas estilizadas) |

**Exemplos rápidos (`curl`):**
```bash
# Saúde do sistema
curl -s http://localhost:8000/api/health | python3 -m json.tool

# Consulta rápida da Vanessa (SuperMix)
curl -s "http://localhost:8000/api/lookup?q=SuperMix" | python3 -m json.tool

# Upload de PDF de amostra testando mascaramento LGPD
curl -s -F "file=@data/samples/pdfs/contrato_rede_hoteis_paulista.pdf" \
  http://localhost:8000/api/contracts/extract-pdf | python3 -m json.tool
```

---

## 6. Como Rodar Localmente (Docker e Nativo)

### Opção A — Docker Compose (Recomendado — 1 comando)

Compatível nativamente com **ARM64 (Apple Silicon M1–M4 / Oracle Ampere)** e **AMD64**:

```bash
# 1. (Opcional) Sem .env, sobe automaticamente em Modo Local (Mock)
cp .env.example .env

# 2. Build multi-stage (Frontend + Backend) e subida na porta 8000
docker compose up --build
```

Acesse **http://localhost:8000** (SPA + API no mesmo container; SQLite persistido no volume `guardiao_data`). Para parar: `docker compose down`.

### Opção B — Desenvolvimento Nativo (Python 3.12 + Node 20)

```bash
# Terminal 1 — Backend FastAPI (:8000)
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend Vite (:5173 com proxy /api -> :8000)
cd frontend
npm install
npm run dev
```

---

## 7. Modo Local (Mock) vs. Modo IA Conectada (Zero Data Retention)

| Característica | Modo Local (Mock) — Padrão | Modo IA Conectada (Claude API) |
| --- | --- | --- |
| **Configuração** | `ANTHROPIC_API_KEY=` (vazia) | `ANTHROPIC_API_KEY=sk-ant-...` no `.env` |
| **Custo de API** | **R$ 0** (100% offline/local) | Sob demanda por PDF/OS auditada (~R$ 600–1.200/mês em produção) |
| **Franquia, Anexo e IPCA** | Camada 1 determinística (100% exata) | Camada 1 determinística (100% exata) |
| **Extração de PDF** | `pypdf` + heurística PT-BR + scrubbing PII | Leitura multimodal nativa (`claude-sonnet-4-5`, inclusive escaneados) + scrubbing PII |
| **Texto Livre de OS** | Motor NLP determinístico em português | Claude com saída estruturada e citação de cláusula |
| **Privacidade (LGPD)** | Nenhum dado sai do servidor | `ZERO_DATA_RETENTION=true` (API corporativa sem treino) + remoção prévia de PII |

---

## 8. Deploy na Oracle Cloud Always Free (Terraform + Caddy)

A pasta [`infra/oracle-free-tier/`](infra/oracle-free-tier/) provisiona toda a infraestrutura na **Oracle Cloud Always Free (R$ 0/mês)** com suporte tanto a **sessão OCI CLI (`SecurityToken`)** quanto a **chave API permanente (`ApiKey`)**.

### Recursos Provisionados
- **Compute Always Free:** `VM.Standard.A1.Flex` (Ampere ARM — padrão **2 OCPU / 12 GB RAM**, até 4 OCPU / 24 GB) ou fallback `VM.Standard.E2.1.Micro` (AMD x86 — 1 OCPU / 1 GB).
- **Rede Isolada:** VCN `10.0.0.0/16`, Internet Gateway, Public Subnet `10.0.1.0/24` e Security List liberando **somente TCP 22 (`ssh_allowed_cidr`), 80 e 443**.
- **Bootstrap (`setup.sh`):** cria **swapfile automático de 2 GB** em VMs com `< 2 GB` RAM (ex.: `E2.1.Micro`), instala Docker + Compose + Caddy, configura `iptables-persistent` liberando apenas `22`, `80` e `443` (evita conflito de `ufw` na imagem Ubuntu 24.04 da OCI), clona e sobe o app em `127.0.0.1:8000` atrás do Caddy (HTTP `:80` se `domain_name = "localhost"`, ou HTTPS automático Let's Encrypt se informar domínio) e agenda **hot backup diário do SQLite** às `03:00 UTC` (retenção de 14 dias em `/var/backups/guardiao-pmoc/`).

### Passo a Passo de Deploy

```bash
# 1. Autentique sua sessão OCI CLI (caso use oci_auth = "SecurityToken")
oci session authenticate --profile-name compara-food --region us-ashburn-1

# 2. Configure suas variáveis (nunca versione terraform.tfvars)
cd infra/oracle-free-tier
cp terraform.tfvars.example terraform.tfvars
# Edite tenancy_ocid, compartment_ocid, oci_config_profile e ssh_allowed_cidr ("$(curl -4 -s https://ifconfig.me)/32")

# 3. Valide e provisione
terraform init
terraform fmt -check
terraform validate
terraform plan
terraform apply
```

Após o `terraform apply`, acompanhe o cloud-init (2–4 min para build Docker):
```bash
ssh ubuntu@<INSTANCE_PUBLIC_IP> "sudo tail -f /var/log/cloud-init-output.log"
```

### Como Validar o Deploy na OCI

Com a infraestrutura no ar, rode localmente (a partir da raiz do repositório):

```bash
OCI_IP="$(terraform -chdir=infra/oracle-free-tier output -raw instance_public_ip)"
APP_URL="$(terraform -chdir=infra/oracle-free-tier output -raw app_url)"

# 1. Saúde da API e carga inicial (36 contratos, 30 OS)
curl -sf "${APP_URL}/api/health" | python3 -m json.tool

# 2. KPIs executivos (R$ 83.999,51/mês total, 24 contratos IPCA)
curl -sf "${APP_URL}/api/dashboard/executive" | python3 -c \
  "import sys,json; d=json.load(sys.stdin); print({k:d[k] for k in ['vazamento_mensal_total_rs','pecas_servicos_fora_contrato_rs','ipca_atrasado_total_rs','ipca_contratos_atrasados_qtd','modo_ia_label']})"

# 3. Cabeçalhos de segurança do Caddy e exportações
curl -sI "${APP_URL}/" | head -n 12
curl -sI "${APP_URL}/api/exports/offline-fallback.xlsx" | head -n 5
curl -sI "${APP_URL}/api/exports/executive-report.html" | head -n 5

# 4. Container healthy, firewall, porta 8000 isolada em loopback, swap e cron de backup
ssh -i ~/.ssh/id_ed25519 "ubuntu@${OCI_IP}" \
  "sudo docker ps --format '{{.Names}} | {{.Status}} | {{.Ports}}' && \
   sudo iptables -L INPUT -n --line-numbers && \
   free -h && \
   cat /etc/cron.d/guardiao-pmoc-backup"
```

Para acompanhar logs em tempo real ou atualizar o app após novo `git push`:

```bash
# Logs do container
ssh -i ~/.ssh/id_ed25519 "ubuntu@${OCI_IP}" "cd /opt/guardiao-pmoc && sudo docker compose logs -f --tail=50"

# Atualizar versão na VM
ssh -i ~/.ssh/id_ed25519 "ubuntu@${OCI_IP}" "cd /opt/guardiao-pmoc && sudo git pull --ff-only && sudo docker compose up -d --build"
```

> **Dica de capacidade Always Free:** se `VM.Standard.A1.Flex` retornar *Out of host capacity* na sua região/AD, alterne `availability_domain_index` (`0`, `1` ou `2`) ou troque temporariamente `instance_shape = "VM.Standard.E2.1.Micro"` no `terraform.tfvars`.

---

## 9. Testes Automatizados & CI/CD

```bash
# Backend (Python 3.12): lint + 17 testes unitários e de integração
cd backend && source .venv/bin/activate && ruff check app tests && pytest -v

# Frontend: build de produção Vite
cd frontend && npm ci && npm run build

# Infraestrutura: formatação e validação Terraform
cd infra/oracle-free-tier && terraform fmt -check && terraform init -backend=false && terraform validate
```

O workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) executa automaticamente os 4 jobs (`backend`, `frontend`, `terraform`, `docker`) em todo `push` e `pull_request` para `main`.

---

## 10. Governança, Segurança & LGPD

- [x] **TOTVS Protheus 100% Read-Only (Zero-Write):** zero escrita direta no banco SQL do ERP; o Financeiro exporta planilhas auditadas (`CSV BOM` / `.xlsx`) e mantém controle fiscal total.
- [x] **WhatsApp Intacto (Anti-Banimento):** zero automação não oficial no número da empresa; o Atendimento copia o texto educado com a cláusula contratual (*human-in-the-loop*).
- [x] **LGPD & Scrubbing Automático de PII:** CPFs, RGs, contas bancárias e chaves PIX são mascarados automaticamente (`scrub_pii`) antes de persistir ou exibir no Atendimento.
- [x] **Aprovação Humana Jurídica:** todo contrato extraído entra como `PENDENTE_JURIDICO` até revisão da Dra. Helena.
- [x] **Plano B Offline:** download imediato de `Resumo_Cobertura_Aprovado.xlsx` / `.csv` para continuidade sem internet.
- [x] **Container & VM Hardened:** imagem multi-stage com usuário não-root (`appuser`), `no-new-privileges`, porta `8000` restrita a `127.0.0.1` atrás do Caddy com cabeçalhos defensivos (`HSTS`, `X-Frame-Options: DENY`, `nosniff`), SSH restrito por CIDR `/32` e backup consistente do SQLite.
