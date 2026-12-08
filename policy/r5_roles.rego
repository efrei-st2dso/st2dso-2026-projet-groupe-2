# R5 – Moindre privilège : l'application ne reçoit que les rôles dont elle a besoin.
package main

import rego.v1

roles_autorises := {"AcrPull", "Storage Blob Data Contributor", "Storage Blob Data Reader"}

deny contains msg if {
	some r in ressources("azurerm_role_assignment")
	not object.get(r.change.after, "role_definition_name", "") in roles_autorises
	msg := sprintf("R5 – %s : rôle « %v » non autorisé (seuls %v le sont)", [r.address, object.get(r.change.after, "role_definition_name", "inconnu"), roles_autorises])
}
