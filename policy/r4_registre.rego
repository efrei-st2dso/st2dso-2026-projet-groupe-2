# R4 – Le registre d'images n'a pas de compte administrateur ni d'accès anonyme.
package main

import rego.v1

deny contains msg if {
	some r in ressources("azurerm_container_registry")
	object.get(r.change.after, "admin_enabled", true) != false
	msg := sprintf("R4 – %s : le compte administrateur du registre doit être désactivé", [r.address])
}

deny contains msg if {
	some r in ressources("azurerm_container_registry")
	object.get(r.change.after, "anonymous_pull_enabled", false) == true
	msg := sprintf("R4 – %s : le téléchargement anonyme des images est interdit", [r.address])
}
