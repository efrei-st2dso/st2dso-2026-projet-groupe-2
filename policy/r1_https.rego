# R1 – Le service n'est joignable qu'en HTTPS.
package main

import rego.v1

deny contains msg if {
	some r in ressources("azurerm_container_app")
	some ingress in object.get(r.change.after, "ingress", [])
	object.get(ingress, "allow_insecure_connections", true) != false
	msg := sprintf("R1 – %s : le HTTP non chiffré doit être refusé (allow_insecure_connections = false)", [r.address])
}
