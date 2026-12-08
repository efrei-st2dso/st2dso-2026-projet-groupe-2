package main

import rego.v1

# Ressources créées ou modifiées par le plan, d'un type donné
ressources(type) := [r |
	some r in input.resource_changes
	r.type == type
	r.change.after != null
]
