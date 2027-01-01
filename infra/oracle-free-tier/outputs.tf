output "instance_public_ip" {
  description = "Endereço IPv4 público da instância OCI"
  value       = oci_core_instance.guardiao_vm.public_ip
}

output "ssh_command" {
  description = "Comando SSH pronto para conectar na instância Ubuntu"
  value       = "ssh ubuntu@${oci_core_instance.guardiao_vm.public_ip}"
}

output "app_url" {
  description = "URL de acesso ao Guardião de Contratos PMOC"
  value       = var.domain_name != "localhost" ? "https://${var.domain_name}" : "http://${oci_core_instance.guardiao_vm.public_ip}"
}
