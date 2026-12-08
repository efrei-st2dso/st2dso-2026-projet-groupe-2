# R3 – Aucun document de candidat ne peut devenir public.
package main

import rego.v1

deny contains msg if {
	some r in ressources("azurerm_storage_account")
	object.get(r.change.after, "allow_nested_items_to_be_public", true) != false
	msg := sprintf("R3 – %s : l'accès public aux conteneurs doit être interdit", [r.address])
}

deny contains msg if {
	some r in ressources("azurerm_storage_container")
	object.get(r.change.after, "container_access_type", "") != "private"
	msg := sprintf("R3 – %s : le conteneur doit être privé (container_access_type = private)", [r.address])
}
