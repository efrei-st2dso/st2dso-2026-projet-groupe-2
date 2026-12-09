data "azurerm_resource_group" "rg" {
  name = var.resource_group_name
}

resource "random_string" "suffixe" {
  length  = 6
  upper   = false
  special = false
}

locals {
  # Dans l'environnement partagé, les noms d'applications doivent être préfixés par projet-g2-
  prefixe = "projet-g2"
}

# --- Identité de l'application -------------------------------------------------
# Une seule identité managée pour le service et le job de purge : elle tire l'image
# du registre et lit/écrit les documents. Aucun mot de passe nulle part.

resource "azurerm_user_assigned_identity" "coffre" {
  name                = "id-${local.prefixe}-coffre"
  resource_group_name = data.azurerm_resource_group.rg.name
  location            = data.azurerm_resource_group.rg.location
}

# --- Registre d'images privé ----------------------------------------------------

resource "azurerm_container_registry" "acr" {
  name                = "acrprojetg2${random_string.suffixe.result}"
  resource_group_name = data.azurerm_resource_group.rg.name
  location            = data.azurerm_resource_group.rg.location
  sku                 = "Basic"
  # Pas de compte administrateur (login/mot de passe partagé) : seulement des identités
  admin_enabled = false
}

resource "azurerm_role_assignment" "coffre_acrpull" {
  scope                = azurerm_container_registry.acr.id
  role_definition_name = "AcrPull"
  principal_id         = azurerm_user_assigned_identity.coffre.principal_id
}

# --- Stockage des documents des candidats ---------------------------------------

resource "azurerm_storage_account" "coffre" {
  name                     = "stprojetg2${random_string.suffixe.result}"
  resource_group_name      = data.azurerm_resource_group.rg.name
  location                 = data.azurerm_resource_group.rg.location
  account_tier             = "Standard"
  account_replication_type = "LRS"

  min_tls_version                 = "TLS1_2"
  https_traffic_only_enabled      = true
  allow_nested_items_to_be_public = false
  # Pas de clé partagée : seules les identités Entra ID ont accès aux documents
  shared_access_key_enabled         = false
  local_user_enabled                = false
  infrastructure_encryption_enabled = true

  blob_properties {
    # Un document supprimé par erreur reste récupérable 7 jours
    delete_retention_policy {
      days = 7
    }
    container_delete_retention_policy {
      days = 7
    }
  }
}

resource "azurerm_storage_container" "documents" {
  name                  = "documents"
  storage_account_id    = azurerm_storage_account.coffre.id
  container_access_type = "private"
}

resource "azurerm_storage_container" "dossiers" {
  name                  = "dossiers"
  storage_account_id    = azurerm_storage_account.coffre.id
  container_access_type = "private"
}

resource "azurerm_role_assignment" "coffre_blob" {
  scope                = azurerm_storage_account.coffre.id
  role_definition_name = "Storage Blob Data Contributor"
  principal_id         = azurerm_user_assigned_identity.coffre.principal_id
}

# --- Journaux et surveillance ----------------------------------------------------

resource "azurerm_log_analytics_workspace" "logs" {
  name                = "log-${local.prefixe}"
  resource_group_name = data.azurerm_resource_group.rg.name
  location            = data.azurerm_resource_group.rg.location
  sku                 = "PerGB2018"
  retention_in_days   = 30
  # Plafond de volume : le budget de l'abonnement est commun à tous les groupes
  daily_quota_gb = 0.5
}

resource "azurerm_application_insights" "coffre" {
  name                = "appi-${local.prefixe}"
  resource_group_name = data.azurerm_resource_group.rg.name
  location            = data.azurerm_resource_group.rg.location
  workspace_id        = azurerm_log_analytics_workspace.logs.id
  application_type    = "web"
}

# --- Le service du coffre ---------------------------------------------------------

resource "azurerm_container_app" "coffre" {
  name                         = "${local.prefixe}-coffre"
  container_app_environment_id = var.container_app_environment_id
  resource_group_name          = data.azurerm_resource_group.rg.name
  revision_mode                = "Single"

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.coffre.id]
  }

  registry {
    server   = azurerm_container_registry.acr.login_server
    identity = azurerm_user_assigned_identity.coffre.id
  }

  secret {
    name  = "appinsights"
    value = azurerm_application_insights.coffre.connection_string
  }

  template {
    min_replicas = 0
    max_replicas = 1

    container {
      name   = "coffre"
      image  = var.image
      cpu    = 0.25
      memory = "0.5Gi"

      env {
        name  = "STOCKAGE_URL"
        value = azurerm_storage_account.coffre.primary_blob_endpoint
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.coffre.client_id
      }
      env {
        name  = "AGENTS_HASHES"
        value = var.agents_hashes
      }
      env {
        name  = "VERSION"
        value = var.image
      }
      env {
        name        = "APPLICATIONINSIGHTS_CONNECTION_STRING"
        secret_name = "appinsights"
      }

      liveness_probe {
        transport = "HTTP"
        port      = 8000
        path      = "/health"
      }
    }
  }

  ingress {
    external_enabled           = true
    target_port                = 8000
    allow_insecure_connections = false

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  depends_on = [azurerm_role_assignment.coffre_acrpull, azurerm_role_assignment.coffre_blob]
}

# --- Purge automatique 30 jours après la décision ---------------------------------

resource "azurerm_container_app_job" "purge" {
  name                         = "${local.prefixe}-purge"
  location                     = data.azurerm_resource_group.rg.location
  resource_group_name          = data.azurerm_resource_group.rg.name
  container_app_environment_id = var.container_app_environment_id
  replica_timeout_in_seconds   = 600

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.coffre.id]
  }

  registry {
    server   = azurerm_container_registry.acr.login_server
    identity = azurerm_user_assigned_identity.coffre.id
  }

  schedule_trigger_config {
    cron_expression          = "0 3 * * *"
    parallelism              = 1
    replica_completion_count = 1
  }

  template {
    container {
      name    = "purge"
      image   = var.image
      cpu     = 0.25
      memory  = "0.5Gi"
      command = ["python", "-m", "coffre.purge"]

      env {
        name  = "STOCKAGE_URL"
        value = azurerm_storage_account.coffre.primary_blob_endpoint
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.coffre.client_id
      }
    }
  }

  depends_on = [azurerm_role_assignment.coffre_acrpull, azurerm_role_assignment.coffre_blob]
}
