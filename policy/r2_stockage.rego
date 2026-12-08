# R2 – Le stockage des documents : TLS 1.2 minimum, HTTPS seul, aucune clé partagée.
package main

import rego.v1

versions_tls_acceptees := {"TLS1_2", "TLS1_3"}

deny contains msg if {
	some r in ressources("azurerm_storage_account")
	not object.get(r.change.after, "min_tls_version", "") in versions_tls_acceptees
	msg := sprintf("R2 – %s : TLS 1.2 minimum exigé", [r.address])
}

deny contains msg if {
	some r in ressources("azurerm_storage_account")
	object.get(r.change.after, "https_traffic_only_enabled", false) != true
	msg := sprintf("R2 – %s : le HTTP non chiffré doit être refusé", [r.address])
}

deny contains msg if {
	some r in ressources("azurerm_storage_account")
	object.get(r.change.after, "shared_access_key_enabled", true) != false
	msg := sprintf("R2 – %s : les clés partagées doivent être désactivées (accès par identité seulement)", [r.address])
}
