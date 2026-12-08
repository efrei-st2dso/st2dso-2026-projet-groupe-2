from datetime import datetime, timedelta, timezone

from conftest import JETON_SOPHIE, PDF, entete

from coffre import api
from coffre.purge import purger


def _dossier_decide(client, dossier):
    client.post(f"/depot/{dossier['jeton_depot']}", files={"fichier": ("f.pdf", PDF, "application/pdf")})
    client.post(f"/api/dossiers/{dossier['id']}/decision", json={"decision": "non_retenu"}, headers=entete(JETON_SOPHIE))


def test_rien_supprime_avant_30_jours(client, dossier):
    _dossier_decide(client, dossier)
    assert purger(api.stockage, datetime.now(timezone.utc) + timedelta(days=29)) == 0
    assert len(api.stockage.lister("documents")) == 1


def test_supprime_apres_30_jours(client, dossier):
    _dossier_decide(client, dossier)
    assert purger(api.stockage, datetime.now(timezone.utc) + timedelta(days=30, minutes=1)) == 1
    assert api.stockage.lister("documents") == []
    docs = client.get(f"/api/dossiers/{dossier['id']}/documents", headers=entete(JETON_SOPHIE)).json()
    assert docs == []


def test_dossier_sans_decision_jamais_supprime(client, dossier):
    client.post(f"/depot/{dossier['jeton_depot']}", files={"fichier": ("f.pdf", PDF, "application/pdf")})
    assert purger(api.stockage, datetime.now(timezone.utc) + timedelta(days=365)) == 0
