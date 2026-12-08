from conftest import JETON_MARC, JETON_SOPHIE, PDF, entete


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_entetes_de_securite(client):
    r = client.get("/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["Cache-Control"] == "no-store"


def test_documentation_api_desactivee(client):
    assert client.get("/docs").status_code == 404


def test_sans_jeton_agent_refuse(client):
    assert client.get("/api/dossiers").status_code == 401
    assert client.get("/api/dossiers", headers=entete("mauvais-jeton")).status_code == 401


def test_parcours_complet(client, dossier):
    # le candidat dépose un PDF par le lien, sans compte
    r = client.post(f"/depot/{dossier['jeton_depot']}", files={"fichier": ("fiche.pdf", PDF, "application/pdf")})
    assert r.status_code == 201
    # l'agent voit le document et le télécharge
    docs = client.get(f"/api/dossiers/{dossier['id']}/documents", headers=entete(JETON_SOPHIE)).json()
    assert len(docs) == 1
    r = client.get(f"/api/dossiers/{dossier['id']}/documents/{docs[0]['id']}", headers=entete(JETON_SOPHIE))
    assert r.status_code == 200 and r.content == PDF
    # décision : le lien de dépôt ne marche plus
    r = client.post(f"/api/dossiers/{dossier['id']}/decision", json={"decision": "retenu"}, headers=entete(JETON_SOPHIE))
    assert r.status_code == 200
    assert client.get(f"/depot/{dossier['jeton_depot']}").status_code == 404


def test_un_autre_agent_ne_voit_rien(client, dossier):
    client.post(f"/depot/{dossier['jeton_depot']}", files={"fichier": ("f.pdf", PDF, "application/pdf")})
    r = client.get(f"/api/dossiers/{dossier['id']}/documents", headers=entete(JETON_MARC))
    assert r.status_code == 404
    assert client.get("/api/dossiers", headers=entete(JETON_MARC)).json() == []


def test_lien_invente_refuse(client):
    assert client.get("/depot/lien-invente").status_code == 404


def test_format_refuse_meme_avec_nom_pdf(client, dossier):
    r = client.post(f"/depot/{dossier['jeton_depot']}", files={"fichier": ("faux.pdf", b"MZ\x90\x00 executable", "application/pdf")})
    assert r.status_code == 415


def test_fichier_trop_gros(client, dossier):
    gros = PDF + b"0" * (5 * 1024 * 1024)
    r = client.post(f"/depot/{dossier['jeton_depot']}", files={"fichier": ("gros.pdf", gros, "application/pdf")})
    assert r.status_code == 413


def test_decision_invalide(client, dossier):
    r = client.post(f"/api/dossiers/{dossier['id']}/decision", json={"decision": "peut-etre"}, headers=entete(JETON_SOPHIE))
    assert r.status_code == 422
