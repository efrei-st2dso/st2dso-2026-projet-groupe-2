"""Suppression des documents 30 jours après la décision.

Lancé chaque jour par un job Azure Container Apps (voir infra/main.tf) :
    python -m coffre.purge
"""
import json
import logging
from datetime import datetime, timedelta, timezone

from coffre.securite import evenement
from coffre.stockage import stockage_depuis_environnement

DELAI = timedelta(days=30)


def purger(stockage, maintenant: datetime | None = None) -> int:
    maintenant = maintenant or datetime.now(timezone.utc)
    supprimes = 0
    for nom in stockage.lister("dossiers", "dossiers/"):
        dossier = json.loads(stockage.lire("dossiers", nom))
        if not dossier.get("decide_le") or dossier.get("purge_le"):
            continue
        if datetime.fromisoformat(dossier["decide_le"]) + DELAI <= maintenant:
            for doc in dossier["documents"]:
                stockage.supprimer("documents", f"{dossier['id']}/{doc['id']}")
                supprimes += 1
            dossier["documents"] = []
            dossier["candidat"] = "(supprimé)"
            dossier["purge_le"] = maintenant.isoformat()
            stockage.ecrire("dossiers", nom, json.dumps(dossier).encode(), "application/json")
            evenement("dossier_purge", dossier=dossier["id"])
    return supprimes


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    n = purger(stockage_depuis_environnement())
    print(f"Documents supprimés : {n}")
