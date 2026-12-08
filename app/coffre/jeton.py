"""Outil de l'administrateur Portelune : crée le jeton d'un agent.

    python -m coffre.jeton agent-sophie

Affiche le jeton (à remettre à l'agent, une seule fois) et la ligne à ajouter dans la
variable AGENTS_HASHES. Le dépôt et le pipeline ne voient que l'empreinte, jamais le jeton.
"""
import sys

from coffre.securite import empreinte, nouveau_jeton

if __name__ == "__main__":
    nom = sys.argv[1] if len(sys.argv) > 1 else "agent"
    jeton = nouveau_jeton()
    print(f"Jeton à remettre à {nom} : {jeton}")
    print(f"À ajouter dans AGENTS_HASHES : {nom}:{empreinte(jeton)}")
