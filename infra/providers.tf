terraform {
  required_version = ">= 1.6"
  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.50"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Emplacement fourni par le pipeline (variables du dépôt TFSTATE_*).
  # L'accès à l'état passe par l'identité OIDC, jamais par une clé du compte de stockage.
  backend "azurerm" {
    use_oidc         = true
    use_azuread_auth = true
  }
}

provider "azurerm" {
  features {
    # L'identité PLAN (lecture seule) n'a pas accès aux données du stockage :
    # Terraform ne lit que la configuration du compte, pas son contenu.
    storage {
      data_plane_available = false
    }
  }
  # Les identités du projet n'ont de droits que sur leur resource group
  resource_provider_registrations = "none"
  # Le compte de stockage n'accepte plus de clé partagée : le provider passe par Entra ID
  storage_use_azuread = true
}
