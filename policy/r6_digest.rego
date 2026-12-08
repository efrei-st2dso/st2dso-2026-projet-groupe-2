# R6 – On déploie une image précise, désignée par son digest, jamais un tag modifiable.
package main

import rego.v1

types_conteneurs := {"azurerm_container_app", "azurerm_container_app_job"}

deny contains msg if {
	some type in types_conteneurs
	some r in ressources(type)
	some template in object.get(r.change.after, "template", [])
	some c in object.get(template, "container", [])
	not regex.match(`@sha256:[0-9a-f]{64}$`, object.get(c, "image", ""))
	msg := sprintf("R6 – %s : l'image doit être désignée par son digest (…@sha256:…), pas par un tag : %v", [r.address, object.get(c, "image", "absente")])
}
