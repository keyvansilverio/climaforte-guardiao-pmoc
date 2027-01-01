variable "oci_auth" {
  description = "Modo de autenticação do provider OCI: 'SecurityToken' (sessão OCI CLI via browser) ou 'ApiKey' (chave API permanente)"
  type        = string
  default     = "SecurityToken"

  validation {
    condition     = contains(["SecurityToken", "ApiKey"], var.oci_auth)
    error_message = "oci_auth deve ser 'SecurityToken' ou 'ApiKey'."
  }
}

variable "oci_config_profile" {
  description = "Nome do perfil em ~/.oci/config quando oci_auth = 'SecurityToken' (ex.: DEFAULT ou compara-food)"
  type        = string
  default     = "DEFAULT"
}

variable "tenancy_ocid" {
  description = "OCID do Tenancy na Oracle Cloud (Profile -> Tenancy)"
  type        = string
}

variable "user_ocid" {
  description = "OCID do Usuário OCI (obrigatório apenas quando oci_auth = 'ApiKey')"
  type        = string
  default     = ""
}

variable "fingerprint" {
  description = "Fingerprint da chave API registrada no usuário OCI (obrigatório apenas quando oci_auth = 'ApiKey')"
  type        = string
  default     = ""
}

variable "private_key_path" {
  description = "Caminho local para a chave privada PEM da API OCI (usado apenas quando oci_auth = 'ApiKey')"
  type        = string
  default     = "~/.oci/oci_api_key.pem"
}

variable "region" {
  description = "Região OCI (ex.: sa-saopaulo-1, sa-vinhedo-1, us-ashburn-1)"
  type        = string
  default     = "sa-saopaulo-1"
}

variable "compartment_ocid" {
  description = "OCID do Compartment onde os recursos serão criados (pode ser o tenancy_ocid)"
  type        = string
}

variable "ssh_public_key_path" {
  description = "Caminho local da chave pública SSH autorizada na VM (ex.: ~/.ssh/id_ed25519.pub)"
  type        = string
  default     = "~/.ssh/id_ed25519.pub"
}

variable "ssh_allowed_cidr" {
  description = "Bloco CIDR autorizado para acesso SSH na porta 22. RECOMENDADO: restrinja ao seu IP fixo (ex.: 203.0.113.10/32)"
  type        = string

  validation {
    condition     = can(cidrnetmask(var.ssh_allowed_cidr))
    error_message = "ssh_allowed_cidr deve ser um CIDR IPv4 válido (ex.: 203.0.113.10/32)."
  }
}

variable "instance_shape" {
  description = "Shape Always Free da OCI: VM.Standard.A1.Flex (Ampere ARM, recomendado) ou VM.Standard.E2.1.Micro (AMD x86)"
  type        = string
  default     = "VM.Standard.A1.Flex"

  validation {
    condition     = contains(["VM.Standard.A1.Flex", "VM.Standard.E2.1.Micro"], var.instance_shape)
    error_message = "Use apenas shapes do Oracle Cloud Always Free: VM.Standard.A1.Flex ou VM.Standard.E2.1.Micro."
  }
}

variable "ocpus" {
  description = "Quantidade de OCPUs para VM.Standard.A1.Flex (Always Free permite até 4 OCPUs no total)"
  type        = number
  default     = 2

  validation {
    condition     = var.ocpus >= 1 && var.ocpus <= 4
    error_message = "Para manter o nível Always Free, ocpus deve estar entre 1 e 4."
  }
}

variable "memory_in_gbs" {
  description = "Memória RAM em GB para VM.Standard.A1.Flex (Always Free permite até 24 GB no total)"
  type        = number
  default     = 12

  validation {
    condition     = var.memory_in_gbs >= 1 && var.memory_in_gbs <= 24
    error_message = "Para manter o nível Always Free, memory_in_gbs deve estar entre 1 e 24."
  }
}

variable "ubuntu_version" {
  description = "Versão do Canonical Ubuntu (24.04 ou 22.04)"
  type        = string
  default     = "24.04"

  validation {
    condition     = contains(["22.04", "24.04"], var.ubuntu_version)
    error_message = "ubuntu_version deve ser 22.04 ou 24.04."
  }
}

variable "availability_domain_index" {
  description = "Índice do Availability Domain (0, 1 ou 2 conforme a região)"
  type        = number
  default     = 0
}

variable "repo_url" {
  description = "URL HTTPS pública do repositório Git para deploy automático via cloud-init"
  type        = string
}

variable "domain_name" {
  description = "Domínio público apontado para o IP da VM para HTTPS automático com Caddy (ou 'localhost' para acesso via IP/HTTP)"
  type        = string
  default     = "localhost"
}
