#!/usr/bin/env bash
# ==============================================================================
# Bootstrap Idempotente — Guardião de Contratos PMOC (ClimaForte)
# Compatível com Ubuntu 22.04/24.04 ARM64 (Ampere A1.Flex) e AMD64 (E2.1.Micro)
# na Oracle Cloud Infrastructure (Always Free).
# ==============================================================================
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive

APP_DIR="${APP_DIR:-/opt/guardiao-pmoc}"
BACKUP_DIR="${BACKUP_DIR:-/var/backups/guardiao-pmoc}"
REPO_URL="${REPO_URL:-}"
DOMAIN_NAME="${DOMAIN_NAME:-localhost}"
CADDYFILE_B64="${CADDYFILE_B64:-}"

log() {
  echo "[guardiao-setup $(date -u +%Y-%m-%dT%H:%M:%SZ)] $*"
}

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Este script deve ser executado como root (sudo)." >&2
  exit 1
fi

log "1/7 — Atualizando pacotes base e dependências..."
apt-get update -y
apt-get install -y \
  ca-certificates \
  curl \
  git \
  gnupg \
  lsb-release \
  ufw \
  iptables-persistent \
  cron \
  gzip

# Swap de 2 GB automático em VMs com pouca RAM (ex.: VM.Standard.E2.1.Micro — 1 GB)
# para garantir build Docker multi-stage sem OOM.
TOTAL_RAM_MB="$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
if [[ "${TOTAL_RAM_MB}" -lt 2048 && ! -f /swapfile ]]; then
  log "RAM detectada (${TOTAL_RAM_MB} MB < 2048 MB): criando swapfile de 2 GB..."
  fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  if ! grep -q '/swapfile' /etc/fstab; then
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
  fi
fi

# ------------------------------------------------------------------------------
# 2. Docker Engine + Docker Compose Plugin (repositório oficial, ARM64 e AMD64)
# ------------------------------------------------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  log "2/7 — Instalando Docker Engine + Docker Compose plugin..."
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg

  ARCH="$(dpkg --print-architecture)"
  CODENAME="$(. /etc/os-release && echo "${VERSION_CODENAME}")"
  echo \
    "deb [arch=${ARCH} signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu ${CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list

  apt-get update -y
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
else
  log "2/7 — Docker já instalado ($(docker --version))."
fi

systemctl enable --now docker
if id -u ubuntu >/dev/null 2>&1; then
  usermod -aG docker ubuntu || true
fi

# ------------------------------------------------------------------------------
# 3. Caddy Reverse Proxy (HTTPS automático com Let's Encrypt)
# ------------------------------------------------------------------------------
if ! command -v caddy >/dev/null 2>&1; then
  log "3/7 — Instalando Caddy..."
  install -m 0755 -d /etc/apt/keyrings
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | gpg --dearmor --yes -o /etc/apt/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    | sed 's#signed-by=/usr/share/keyrings/caddy-stable-archive-keyring.gpg#signed-by=/etc/apt/keyrings/caddy-stable-archive-keyring.gpg#g' \
    > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y
  apt-get install -y caddy
else
  log "3/7 — Caddy já instalado ($(caddy version))."
fi

# ------------------------------------------------------------------------------
# 4. Firewall: OCI iptables quirk + UFW (SOMENTE 22, 80 e 443 abertas)
# ------------------------------------------------------------------------------
log "4/7 — Configurando iptables (OCI quirk) e UFW..."

# Imagens Ubuntu da OCI incluem uma regra `REJECT --reject-with icmp-host-prohibited`
# na chain INPUT que bloqueia portas 80/443 mesmo quando liberadas na Security List.
# Inserimos regras ACCEPT idempotentes para 22, 80 e 443 ANTES de qualquer REJECT.
insert_iptables_before_reject() {
  local port="$1"
  if ! iptables -C INPUT -p tcp --dport "${port}" -m conntrack --ctstate NEW,ESTABLISHED -j ACCEPT 2>/dev/null; then
    local reject_line
    reject_line="$(iptables -L INPUT --line-numbers -n | awk '/REJECT/ {print $1; exit}')"
    if [[ -n "${reject_line}" ]]; then
      iptables -I INPUT "${reject_line}" -p tcp --dport "${port}" -m conntrack --ctstate NEW,ESTABLISHED -j ACCEPT
    else
      iptables -A INPUT -p tcp --dport "${port}" -m conntrack --ctstate NEW,ESTABLISHED -j ACCEPT
    fi
  fi
}

insert_iptables_before_reject 22
insert_iptables_before_reject 80
insert_iptables_before_reject 443
netfilter-persistent save || true

# Configura UFW mantendo tudo fechado exceto SSH, HTTP e HTTPS
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment 'SSH'
ufw allow 80/tcp comment 'HTTP Caddy ACME/Redirect'
ufw allow 443/tcp comment 'HTTPS Caddy'
ufw --force enable

# ------------------------------------------------------------------------------
# 5. Clone / Atualização do Repositório e Deploy com Docker Compose
# ------------------------------------------------------------------------------
log "5/7 — Preparando repositório e iniciando aplicação via Docker Compose..."

if [[ -n "${REPO_URL}" ]]; then
  if [[ -d "${APP_DIR}/.git" ]]; then
    log "Repositório já existe em ${APP_DIR}; atualizando branch atual..."
    git -C "${APP_DIR}" pull --ff-only
  else
    mkdir -p "$(dirname "${APP_DIR}")"
    git clone "${REPO_URL}" "${APP_DIR}"
  fi
fi

if [[ -d "${APP_DIR}" ]]; then
  # Cria .env apenas se não existir, preservando segredos (ex.: ANTHROPIC_API_KEY)
  if [[ ! -f "${APP_DIR}/.env" ]]; then
    if [[ "${DOMAIN_NAME}" != "localhost" ]]; then
      ORIGINS="https://${DOMAIN_NAME},http://localhost:8000"
    else
      ORIGINS="http://localhost:8000"
    fi

    cat > "${APP_DIR}/.env" <<EOF
# Configuração gerada automaticamente em produção (OCI Always Free)
# Preencha ANTHROPIC_API_KEY e rode 'docker compose up -d' para ativar IA real.
ANTHROPIC_API_KEY=
LLM_MODEL=claude-sonnet-4-5
ZERO_DATA_RETENTION=true
DB_PATH=/app/data/db/guardiao_pmoc.db
ALLOWED_ORIGINS=${ORIGINS}
PORT=8000
IPCA_ANNUAL_RATE=0.051
# Vincula porta 8000 apenas ao loopback — acesso externo exclusivamente via Caddy (80/443)
LISTEN_ADDR=127.0.0.1
EOF
    chmod 600 "${APP_DIR}/.env"
  fi

  if [[ -f "${APP_DIR}/docker-compose.yml" ]]; then
    docker compose -f "${APP_DIR}/docker-compose.yml" up -d --build
  fi
else
  log "AVISO: ${APP_DIR} não encontrado e REPO_URL vazio — pulando docker compose up."
fi

# ------------------------------------------------------------------------------
# 6. Configuração do Caddy Reverse Proxy
# ------------------------------------------------------------------------------
log "6/7 — Configurando Caddyfile para domínio '${DOMAIN_NAME}'..."

if [[ -n "${CADDYFILE_B64}" ]]; then
  echo "${CADDYFILE_B64}" | base64 -d > /etc/caddy/Caddyfile
elif [[ -f "${APP_DIR}/infra/oracle-free-tier/Caddyfile" ]]; then
  cp "${APP_DIR}/infra/oracle-free-tier/Caddyfile" /etc/caddy/Caddyfile
fi

# Se DOMAIN_NAME for "localhost" sem DNS configurado, aceita HTTP na porta 80 (:80)
# para permitir acesso direto pelo IP público da OCI durante a demonstração.
CADDY_SITE="${DOMAIN_NAME}"
if [[ "${DOMAIN_NAME}" == "localhost" ]]; then
  CADDY_SITE=":80"
fi

mkdir -p /etc/systemd/system/caddy.service.d
cat > /etc/systemd/system/caddy.service.d/override.conf <<EOF
[Service]
Environment="DOMAIN_NAME=${CADDY_SITE}"
EOF

systemctl daemon-reload
systemctl enable caddy
systemctl restart caddy

# ------------------------------------------------------------------------------
# 7. Backup Diário Seguro do SQLite (Hot Backup + Retenção de 14 dias)
# ------------------------------------------------------------------------------
log "7/7 — Configurando backup diário automatizado do SQLite..."

mkdir -p "${BACKUP_DIR}"
chmod 750 "${BACKUP_DIR}"

cat > /usr/local/bin/backup-guardiao-db.sh <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="/var/backups/guardiao-pmoc"
CONTAINER_NAME="climaforte-guardiao-pmoc"
TIMESTAMP="$(date -u +%Y%m%d_%H%M%S)"
TMP_IN_CONTAINER="/tmp/guardiao_backup_${TIMESTAMP}.db"
OUT_FILE="${BACKUP_DIR}/guardiao_pmoc_${TIMESTAMP}.db.gz"

mkdir -p "${BACKUP_DIR}"

# Executa hot backup consistente via API sqlite3.Connection.backup() dentro do container
docker exec "${CONTAINER_NAME}" python -c "
import sqlite3
src = sqlite3.connect('/app/data/db/guardiao_pmoc.db')
dst = sqlite3.connect('${TMP_IN_CONTAINER}')
with dst:
    src.backup(dst)
dst.close()
src.close()
"

docker cp "${CONTAINER_NAME}:${TMP_IN_CONTAINER}" - | gzip -9 > "${OUT_FILE}"
docker exec "${CONTAINER_NAME}" rm -f "${TMP_IN_CONTAINER}"

chmod 600 "${OUT_FILE}"

# Retenção de 14 dias
find "${BACKUP_DIR}" -type f -name 'guardiao_pmoc_*.db.gz' -mtime +14 -delete
EOF

chmod 750 /usr/local/bin/backup-guardiao-db.sh

cat > /etc/cron.d/guardiao-pmoc-backup <<'EOF'
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
# Backup diário às 03:00 UTC do banco SQLite do Guardião PMOC
0 3 * * * root /usr/local/bin/backup-guardiao-db.sh >> /var/log/guardiao-backup.log 2>&1
EOF
chmod 644 /etc/cron.d/guardiao-pmoc-backup

log "Setup concluído com sucesso! Aplicação disponível via Caddy (${CADDY_SITE} -> 127.0.0.1:8000)."
