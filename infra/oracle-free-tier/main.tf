terraform {
  required_version = ">= 1.5.0"

  required_providers {
    oci = {
      source  = "oracle/oci"
      version = "~> 6.0"
    }
  }
}

provider "oci" {
  auth                = var.oci_auth
  config_file_profile = var.oci_auth == "SecurityToken" ? var.oci_config_profile : null
  tenancy_ocid        = var.tenancy_ocid
  user_ocid           = var.oci_auth == "ApiKey" ? var.user_ocid : null
  fingerprint         = var.oci_auth == "ApiKey" ? var.fingerprint : null
  private_key_path    = var.oci_auth == "ApiKey" ? pathexpand(var.private_key_path) : null
  region              = var.region
}

# ------------------------------------------------------------------------------
# Data Sources: Availability Domain e imagem oficial Canonical Ubuntu (ARM/x86)
# ------------------------------------------------------------------------------
data "oci_identity_availability_domains" "ads" {
  compartment_id = var.tenancy_ocid
}

data "oci_core_images" "ubuntu" {
  compartment_id           = var.compartment_ocid
  operating_system         = "Canonical Ubuntu"
  operating_system_version = var.ubuntu_version
  shape                    = var.instance_shape
  sort_by                  = "TIMECREATED"
  sort_order               = "DESC"
}

locals {
  is_flex_shape = endswith(var.instance_shape, ".Flex")

  cloud_init_script = join("\n", [
    "#!/usr/bin/env bash",
    "set -euo pipefail",
    "export REPO_URL='${var.repo_url}'",
    "export DOMAIN_NAME='${var.domain_name}'",
    "export CADDYFILE_B64='${base64encode(file("${path.module}/Caddyfile"))}'",
    file("${path.module}/setup.sh"),
  ])
}

# ------------------------------------------------------------------------------
# Networking: VCN, Internet Gateway, Route Table, Security List e Public Subnet
# ------------------------------------------------------------------------------
resource "oci_core_vcn" "guardiao_vcn" {
  compartment_id = var.compartment_ocid
  cidr_blocks    = ["10.0.0.0/16"]
  display_name   = "climaforte-guardiao-vcn"
  dns_label      = "guardiaovcn"
}

resource "oci_core_internet_gateway" "guardiao_igw" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.guardiao_vcn.id
  display_name   = "climaforte-guardiao-igw"
  enabled        = true
}

resource "oci_core_route_table" "guardiao_rt" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.guardiao_vcn.id
  display_name   = "climaforte-guardiao-public-rt"

  route_rules {
    destination       = "0.0.0.0/0"
    destination_type  = "CIDR_BLOCK"
    network_entity_id = oci_core_internet_gateway.guardiao_igw.id
    description       = "Rota padrão para Internet via IGW"
  }
}

resource "oci_core_security_list" "guardiao_sl" {
  compartment_id = var.compartment_ocid
  vcn_id         = oci_core_vcn.guardiao_vcn.id
  display_name   = "climaforte-guardiao-sl"

  # Egress: permite saída para apt, Docker Hub, GitHub, Let's Encrypt e Anthropic API
  egress_security_rules {
    protocol    = "all"
    destination = "0.0.0.0/0"
    stateless   = false
    description = "Permite tráfego de saída"
  }

  # Ingress 1: SSH (TCP 22) restrito exclusivamente ao CIDR autorizado
  ingress_security_rules {
    protocol    = "6"
    source      = var.ssh_allowed_cidr
    stateless   = false
    description = "SSH restrito ao CIDR administrativo"

    tcp_options {
      min = 22
      max = 22
    }
  }

  # Ingress 2: HTTP (TCP 80) para desafio ACME Let's Encrypt e redirecionamento HTTPS
  ingress_security_rules {
    protocol    = "6"
    source      = "0.0.0.0/0"
    stateless   = false
    description = "HTTP público (Caddy redirect + ACME)"

    tcp_options {
      min = 80
      max = 80
    }
  }

  # Ingress 3: HTTPS (TCP 443) público via Caddy reverse proxy
  ingress_security_rules {
    protocol    = "6"
    source      = "0.0.0.0/0"
    stateless   = false
    description = "HTTPS público (Caddy TLS automático)"

    tcp_options {
      min = 443
      max = 443
    }
  }
}

resource "oci_core_subnet" "guardiao_public_subnet" {
  compartment_id             = var.compartment_ocid
  vcn_id                     = oci_core_vcn.guardiao_vcn.id
  cidr_block                 = "10.0.1.0/24"
  display_name               = "climaforte-guardiao-public-subnet"
  dns_label                  = "guardiaopub"
  route_table_id             = oci_core_route_table.guardiao_rt.id
  security_list_ids          = [oci_core_security_list.guardiao_sl.id]
  prohibit_public_ip_on_vnic = false
}

# ------------------------------------------------------------------------------
# Compute Instance: Oracle Cloud Always Free (Ampere A1.Flex ou E2.1.Micro)
# ------------------------------------------------------------------------------
resource "oci_core_instance" "guardiao_vm" {
  availability_domain = data.oci_identity_availability_domains.ads.availability_domains[var.availability_domain_index].name
  compartment_id      = var.compartment_ocid
  display_name        = "climaforte-guardiao-pmoc"
  shape               = var.instance_shape

  dynamic "shape_config" {
    for_each = local.is_flex_shape ? [1] : []
    content {
      ocpus         = var.ocpus
      memory_in_gbs = var.memory_in_gbs
    }
  }

  create_vnic_details {
    subnet_id        = oci_core_subnet.guardiao_public_subnet.id
    assign_public_ip = true
    display_name     = "guardiao-primary-vnic"
    hostname_label   = "guardiao-pmoc"
  }

  source_details {
    source_type             = "image"
    source_id               = data.oci_core_images.ubuntu.images[0].id
    boot_volume_size_in_gbs = 50
  }

  metadata = {
    ssh_authorized_keys = file(pathexpand(var.ssh_public_key_path))
    user_data           = base64encode(local.cloud_init_script)
  }

  lifecycle {
    ignore_changes = [
      source_details[0].source_id,
    ]
  }
}
