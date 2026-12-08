output "url" {
  value = "https://${azurerm_container_app.coffre.ingress[0].fqdn}"
}

output "acr_login_server" {
  value = azurerm_container_registry.acr.login_server
}

output "acr_name" {
  value = azurerm_container_registry.acr.name
}

# Image actuellement déployée : le plan des pull requests la reprend telle quelle
output "image" {
  value = var.image
}
