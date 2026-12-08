"""Authentification des agents, liens de dépôt et journal de sécurité."""
import hashlib
import hmac
import json
import logging
import os
import secrets

journal = logging.getLogger("coffre.securite")


def empreinte(jeton: str) -> str:
    """SHA-256 d'un jeton : on ne stocke jamais un jeton en clair, seulement son empreinte."""
    return hashlib.sha256(jeton.encode()).hexdigest()


def nouveau_jeton() -> str:
    """Jeton aléatoire de 256 bits, impossible à deviner."""
    return secrets.token_urlsafe(32)


def agents_autorises() -> dict[str, str]:
    """Lit AGENTS_HASHES = "agent-a:empreinte,agent-b:empreinte" (empreintes seulement, pas les jetons)."""
    agents = {}
    for paire in os.environ.get("AGENTS_HASHES", "").split(","):
        if ":" in paire:
            nom, h = paire.strip().split(":", 1)
            agents[nom.strip()] = h.strip().lower()
    return agents


def agent_du_jeton(jeton: str) -> str | None:
    h = empreinte(jeton)
    trouve = None
    for nom, attendu in agents_autorises().items():
        # Comparaison en temps constant : le temps de réponse ne révèle rien du jeton.
        if hmac.compare_digest(h, attendu):
            trouve = nom
    return trouve


def evenement(nom: str, **details) -> None:
    """Événement de sécurité au format JSON, envoyé dans les journaux (Application Insights en production)."""
    journal.warning(json.dumps({"evenement": nom, **details}, ensure_ascii=False))
