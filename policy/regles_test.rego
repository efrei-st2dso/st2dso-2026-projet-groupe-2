package main

import rego.v1

digest := "acrprojetg2abc123.azurecr.io/coffre@sha256:8953779a3210f41f51a987a82ebf2c90d3e02f0d7715df970d1838c7ae82bac3"

plan(type, after) := {"resource_changes": [{
	"address": sprintf("%s.test", [type]),
	"type": type,
	"change": {"actions": ["create"], "after": after},
}]}

stockage_sain := {
	"min_tls_version": "TLS1_2",
	"https_traffic_only_enabled": true,
	"shared_access_key_enabled": false,
	"allow_nested_items_to_be_public": false,
}

app(ingress, image) := {
	"ingress": [{"allow_insecure_connections": ingress}],
	"template": [{"container": [{"image": image}]}],
}

# R1
test_r1_accepte_https_seul if count(deny) == 0 with input as plan("azurerm_container_app", app(false, digest))

test_r1_refuse_http if count(deny) == 1 with input as plan("azurerm_container_app", app(true, digest))

# R2
test_r2_accepte_stockage_sain if count(deny) == 0 with input as plan("azurerm_storage_account", stockage_sain)

test_r2_refuse_tls10 if {
	count(deny) == 1 with input as plan("azurerm_storage_account", object.union(stockage_sain, {"min_tls_version": "TLS1_0"}))
}

test_r2_refuse_http if {
	count(deny) == 1 with input as plan("azurerm_storage_account", object.union(stockage_sain, {"https_traffic_only_enabled": false}))
}

test_r2_refuse_cles_partagees if {
	count(deny) == 1 with input as plan("azurerm_storage_account", object.union(stockage_sain, {"shared_access_key_enabled": true}))
}

# R3
test_r3_refuse_conteneurs_publics_autorises if {
	count(deny) == 1 with input as plan("azurerm_storage_account", object.union(stockage_sain, {"allow_nested_items_to_be_public": true}))
}

test_r3_accepte_conteneur_prive if count(deny) == 0 with input as plan("azurerm_storage_container", {"container_access_type": "private"})

test_r3_refuse_conteneur_public if count(deny) == 1 with input as plan("azurerm_storage_container", {"container_access_type": "blob"})

# R4
test_r4_accepte_registre_sans_admin if count(deny) == 0 with input as plan("azurerm_container_registry", {"admin_enabled": false})

test_r4_refuse_admin if count(deny) == 1 with input as plan("azurerm_container_registry", {"admin_enabled": true})

test_r4_refuse_acces_anonyme if {
	count(deny) == 1 with input as plan("azurerm_container_registry", {"admin_enabled": false, "anonymous_pull_enabled": true})
}

# R5
test_r5_accepte_acrpull if count(deny) == 0 with input as plan("azurerm_role_assignment", {"role_definition_name": "AcrPull"})

test_r5_refuse_owner if count(deny) == 1 with input as plan("azurerm_role_assignment", {"role_definition_name": "Owner"})

# R6
test_r6_refuse_tag_latest if {
	count(deny) == 1 with input as plan("azurerm_container_app", app(false, "acrprojetg2abc123.azurecr.io/coffre:latest"))
}

test_r6_refuse_job_sans_digest if {
	count(deny) == 1 with input as plan("azurerm_container_app_job", {"template": [{"container": [{"image": "python:3.12"}]}]})
}

# Une suppression (after = null) n'est jamais refusée
test_suppression_ignoree if {
	count(deny) == 0 with input as {"resource_changes": [{
		"address": "azurerm_storage_account.ancien",
		"type": "azurerm_storage_account",
		"change": {"actions": ["delete"], "after": null},
	}]}
}
