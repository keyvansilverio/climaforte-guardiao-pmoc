# Guardião de Contratos PMOC — ClimaForte

MVP web de auditoria contratual e proteção de receita para operações B2B de manutenção HVAC/PMOC, desenhado para estancar o vazamento recorrente de **~R$ 84.000/mês** na ClimaForte sem alterar o ERP Protheus e sem colocar em risco a conta comercial de WhatsApp.

---

## 1. Contexto do MVP ClimaForte

### O Problema (~R$ 84.000/mês em vazamento recorrente)

| Frente de Vazamento | Impacto Mensal Estimado | Causa Raiz |
| --- | ---: | --- |
| **Peças, serviços e visitas fora de contrato** | **~R$ 67.500/mês** | Peças excluídas em cláusula (compressores, placas inversoras/eletrônicas, válvulas de expansão, gás acima da cota), danos causados por terceiros/obras, máquinas fora do Anexo e franquias mensais excedidas executadas sem faturamento extra. |
| **Reajustes de IPCA atrasados** | **~R$ 16.500/mês** | **24 contratos ativos** com 1 ou 2 ciclos anuais de reajuste IPCA (5,1% a.a.) vencidos e não aplicados na fatura recorrente. |
| **Total recuperável mapeado** | **~R$ 84.000/mês** | **> R$ 1 milhão/ano** em margem operacional recuperável com governança contratual. |

### As 4 Telas do MVP

1. **Visão Executiva (Beto — CEO):** KPIs em linguagem de negócio (sem jargão técnico), breakdown por categoria de vazamento, projeção de recuperação em 30 e 60 dias, selo de modo (`Modo Local (Mock)` vs. `IA Conectada`) e exportação em 1 clique (**Relatório Executivo HTML/PDF**, **CSV** e **Planilha Offline `.xlsx`**).
2. **Consulta Rápida PMOC (Vanessa — Atendimento):** busca instantânea por cliente ou CNPJ com **semáforo de cobertura** (🟢 Coberto / 🟡 Atenção / 🔴 Fora de Cobertura ou Franquia Estourada), medidor de franquia mensal de visitas, lista de equipamentos/tags do Anexo e botão **"Copiar texto de orçamento para WhatsApp"**.
3. **Fila de Aprovação Jurídica (Dra. Helena — Jurídico):** revisão humana obrigatória de contratos extraídos de PDF com citações de página e cláusula original, alerta de baixa confiança para PDFs escaneados, upload de novo contrato PDF com remoção automática de PII e edição/aprovação inline.
4. **Auditor de OS & Reajustes IPCA (Lucas & Cláudia — Financeiro):**
   - **Auditor de OS (Auvo):** fila filtrável de Ordens de Serviço com cobrança extra devida, motivo/cláusula, valor faturável estimado, funil de faturamento (`Pendente` → `Orçamento Enviado` → `Aprovado Cliente` → `Faturado`), re-auditoria em lote e simulador de nova OS.
   - **Reajustes IPCA:** painel dos 24 contratos atrasados + vencimentos dos próximos 30 dias com cálculo composto, ganho mensal estimado, marcação de notificação e exportação CSV/XLSX.

> Documentação detalhada da arquitetura híbrida e endpoints REST em [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## 2. Como Rodar Localmente

### Opção A — Com Docker (Recomendado — 1 comando)

Compatível nativamente com **ARM64 (Apple Silicon M1–M4 / Oracle Ampere)** e **AMD64 (x86_64)**.

```bash
# 1. (Opcional) Personalize variáveis de ambiente; sem .env o app já sobe em Modo Local (Mock)
cp .env.example .env

# 2. Build multi-stage (Frontend React/Vite + Backend Python 3.12) e inicialização
docker compose up --build
```

Acesse no navegador: **http://localhost:8000** (API + interface SPA servidos no mesmo container; documentação Swagger em **http://localhost:8000/docs**).

O banco SQLite é persistido automaticamente no volume nomeado `guardiao_data` (`/app/data/db/guardiao_pmoc.db`). Para encerrar:

```bash
docker compose down
```

### Opção B — Sem Docker (Python 3.12 + Node 20 / Vite)

#### Backend (FastAPI — porta `8000`)

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

#### Frontend (React + Vite — porta `5173`, com proxy automático para `/api`)

Em outro terminal:

```bash
cd frontend
npm install
npm run dev
```

Acesse: **http://localhost:5173**

#### Validação Automatizada Local

```bash
# Backend: lint + testes unitários e de API
cd backend && source .venv/bin/activate && ruff check . && pytest -v

# Frontend: build de produção
cd frontend && npm run build
```

---

## 3. Modo Local (Mock) vs. Modo IA Real (Zero Data Retention)

O MVP foi arquitetado em **motor híbrido de duas camadas** (regras determinísticas + interpretação de texto/PDF) e funciona integralmente **sem chave de API**:

| Característica | Modo Local (Mock) — Padrão | Modo IA Conectada (Claude API) |
| --- | --- | --- |
| **Configuração** | `ANTHROPIC_API_KEY=` (vazia ou ausente) | `ANTHROPIC_API_KEY=sk-ant-...` no `.env` |
| **Custo de inferência** | **R$ 0** (100% local / offline) | Sob demanda por contrato/OS auditada |
| **Regras de Franquia, Anexo e IPCA** | Camada 1 determinística (100% exata) | Camada 1 determinística (100% exata) |
| **Extração de PDF** | Leitura via `pypdf` + heurística PT-BR + scrubbing de PII | Leitura nativa de PDF (inclusive escaneados) via `claude-sonnet-4-5` + scrubbing de PII |
| **Análise de texto livre da OS** | Motor NLP determinístico em português | Claude com citação estruturada de cláusulas |
| **Privacidade (LGPD)** | Nenhum dado sai da máquina | `ZERO_DATA_RETENTION=true` (API corporativa sem treinamento) + remoção prévia de PII |

Para ativar o **Modo IA Real**, copie `.env.example` para `.env`, preencha `ANTHROPIC_API_KEY` e reinicie o serviço (`docker compose up -d`).

---

## 4. Deploy na Oracle Cloud Always Free (Passo a Passo com Terraform)

A infraestrutura em [`infra/oracle-free-tier/`](infra/oracle-free-tier/) provisiona uma VM completa dentro dos limites do **Oracle Cloud Always Free** (custo mensal R$ 0), com VCN isolada, Security List restrita, Docker Compose, **HTTPS automático via Caddy (Let's Encrypt)** e **backup diário do SQLite**.

### Recursos Provisionados (100% Always Free)

- **Compute:** `VM.Standard.A1.Flex` (Ampere ARM — padrão **2 OCPU / 12 GB RAM**, configurável até 4 OCPU / 24 GB) ou alternativa `VM.Standard.E2.1.Micro` (AMD x86 — 1 GB RAM).
- **Sistema Operacional:** Canonical Ubuntu 24.04 LTS (ou 22.04) selecionado automaticamente para a arquitetura da instância.
- **Rede & Firewall:** VCN `10.0.0.0/16`, Internet Gateway, Public Subnet `10.0.1.0/24` e Security List permitindo **somente** entrada TCP `22` (restrita a `ssh_allowed_cidr`), `80` e `443`.
- **Bootstrap (`setup.sh`):** idempotente; instala Docker + Compose plugin + Caddy, resolve o quirk de `iptables` das imagens Ubuntu na OCI mantendo `ufw` ativo, sobe a aplicação vinculada exclusivamente a `127.0.0.1:8000` (acessível apenas via Caddy) e agenda backup diário do SQLite (`03:00 UTC`, retenção de 14 dias em `/var/backups/guardiao-pmoc/`).

### Passo a Passo

1. **Pré-requisitos:** conta Oracle Cloud (OCI), chave API gerada no Console OCI (`~/.oci/oci_api_key.pem`), par de chaves SSH (`~/.ssh/id_ed25519.pub`) e [Terraform >= 1.5](https://developer.hashicorp.com/terraform/install).
2. **Configure as variáveis (nunca versione `terraform.tfvars`):**

```bash
cd infra/oracle-free-tier
cp terraform.tfvars.example terraform.tfvars
```

Edite `terraform.tfvars` com seus OCIDs, a URL do repositório (`repo_url`), o seu IP público em `ssh_allowed_cidr` (ex.: `$(curl -s ifconfig.me)/32`) e o domínio desejado em `domain_name` (ou `"localhost"` para acesso inicial por IP/HTTP).

3. **Valide e aplique a infraestrutura:**

```bash
terraform init
terraform fmt -check
terraform validate
terraform plan
terraform apply
```

4. **Aponte o DNS (para HTTPS automático):** crie um registro DNS tipo `A` apontando `domain_name` para o `instance_public_ip` exibido no output do Terraform. O Caddy emite e renova automaticamente o certificado TLS Let's Encrypt.
5. **(Opcional) Ative a IA Real na VM:**

```bash
# Use o ssh_command retornado pelo Terraform
ssh ubuntu@<INSTANCE_PUBLIC_IP>

sudo nano /opt/guardiao-pmoc/.env   # preencha ANTHROPIC_API_KEY
cd /opt/guardiao-pmoc && sudo docker compose up -d
```

6. **Acompanhe o bootstrap inicial (cloud-init):**

```bash
sudo tail -f /var/log/cloud-init-output.log
```

---

## 5. Checklist de Segurança, Governança e LGPD

- [x] **TOTVS Protheus 100% Read-Only (Zero-Write):** nenhuma escrita, integração invasiva ou faturamento automático no ERP. O Financeiro exporta planilhas auditadas (`CSV UTF-8 BOM` / `.xlsx`) e mantém o controle final.
- [x] **WhatsApp Intacto (Anti-Banimento):** zero automação não oficial ou disparo em massa. O sistema gera texto cordial com a cláusula contratual e a equipe clica em **"Copiar texto para WhatsApp"** (human-in-the-loop).
- [x] **LGPD & Sem PII:** CPFs, RGs, contas bancárias e chaves PIX são removidos automaticamente (`scrub_pii`) na extração de PDFs; nenhum dado pessoal sensível é exposto no Atendimento.
- [x] **Zero Data Retention:** `ZERO_DATA_RETENTION=true` por padrão; modo local permite operação completa sem qualquer tráfego externo de contratos.
- [x] **Aprovação Humana Jurídica:** contratos extraídos de PDF entram sempre como `PENDENTE_JURIDICO` até revisão e aprovação da Dra. Helena.
- [x] **Plano B Offline:** download imediato de `Resumo_Cobertura_Aprovado.xlsx` / `.csv` para contingência sem internet.
- [x] **Container & Infraestrutura Hardened:** imagem multi-stage executando como usuário não-root (`appuser`), `no-new-privileges`, `HEALTHCHECK` nativo, porta `8000` isolada em `127.0.0.1` atrás do Caddy com cabeçalhos defensivos (`HSTS`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`), SSH restrito a CIDR administrativo e backup diário consistente do SQLite.
- [x] **Higiene de Segredos:** `.gitignore` bloqueia `.env`, `*.db`, `*.tfstate*`, `terraform.tfvars` e chaves privadas `*.pem`/`*.key`.
