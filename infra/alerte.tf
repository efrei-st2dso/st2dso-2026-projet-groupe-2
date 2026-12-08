# --- Menace E6 : une attaque en cours doit être vue ---------------------------------
# Plus de 20 refus (401, 403, 404, 415) en 5 minutes : quelqu'un essaie des jetons,
# des dossiers ou des liens au hasard. L'alerte part par e-mail.

resource "azurerm_monitor_action_group" "securite" {
  name                = "ag-${local.prefixe}-securite"
  resource_group_name = data.azurerm_resource_group.rg.name
  short_name          = "coffreg2"

  dynamic "email_receiver" {
    for_each = var.alert_email == "" ? [] : [var.alert_email]
    content {
      name                    = "equipe"
      email_address           = email_receiver.value
      use_common_alert_schema = true
    }
  }
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "refus" {
  name                 = "alerte-${local.prefixe}-refus-repetes"
  resource_group_name  = data.azurerm_resource_group.rg.name
  location             = data.azurerm_resource_group.rg.location
  description          = "Plus de 20 accès refusés en 5 minutes sur le coffre : tentative d'accès probable"
  severity             = 1
  scopes               = [azurerm_application_insights.coffre.id]
  evaluation_frequency = "PT5M"
  window_duration      = "PT5M"

  criteria {
    query                   = <<-KQL
      requests
      | where resultCode in ("401", "403", "404", "415")
    KQL
    time_aggregation_method = "Count"
    operator                = "GreaterThan"
    threshold               = 20

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.securite.id]
  }
}
