import pytest
from fastapi.testclient import TestClient

from coffre import api
from coffre.securite import empreinte
from coffre.stockage import StockageLocal

# Jetons de TEST uniquement (aucun lien avec la production)
JETON_SOPHIE = "jeton-de-test-sophie"
JETON_MARC = "jeton-de-test-marc"
PDF = b"%PDF-1.4\n% document de test\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AGENTS_HASHES", f"agent-sophie:{empreinte(JETON_SOPHIE)},agent-marc:{empreinte(JETON_MARC)}")
    monkeypatch.setattr(api, "stockage", StockageLocal(str(tmp_path)))
    return TestClient(api.app)


def entete(jeton):
    return {"Authorization": f"Bearer {jeton}"}


@pytest.fixture
def dossier(client):
    r = client.post("/api/dossiers", json={"candidat": "Karim Test"}, headers=entete(JETON_SOPHIE))
    assert r.status_code == 201
    corps = r.json()
    corps["jeton_depot"] = corps["lien_depot"].rsplit("/", 1)[1]
    return corps
