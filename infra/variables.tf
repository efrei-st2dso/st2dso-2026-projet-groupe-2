variable "resource_group_name" {
  description = "Resource group du projet, créé par le formateur"
  type        = string
}

variable "container_app_environment_id" {
  description = "Environnement Container Apps partagé (variable du dépôt AZURE_CONTAINER_APP_ENVIRONMENT_ID)"
  type        = string
}

variable "image" {
  description = "Image du coffre, toujours désignée par son digest (registre@sha256:...)"
  type        = string
}

variable "agents_hashes" {
  description = "Empreintes SHA-256 des jetons des agents RH (agent:empreinte,...). Jamais les jetons eux-mêmes."
  type        = string
  default     = ""
}

variable "alert_email" {
  description = "Adresse qui reçoit les alertes de sécurité (vide : pas d'envoi d'e-mail)"
  type        = string
  default     = ""
}
