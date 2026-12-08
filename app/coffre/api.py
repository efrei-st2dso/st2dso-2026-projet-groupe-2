"""Coffre de documents Portelune.

- un agent crée un dossier et reçoit un lien de dépôt pour le candidat ;
- le candidat dépose ses documents par ce lien, sans compte ;
- seul l'agent du dossier lit les documents, puis indique la décision ;
- les documents sont supprimés 30 jours après la décision (coffre.purge).
"""
import html
import json
import logging
import os
import uuid
from datetime import datetime, timezone

# Télémétrie vers Application Insights (E6), seulement si la connexion est fournie (production).
if os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
    from azure.monitor.opentelemetry import configure_azure_monitor

    configure_azure_monitor(logger_name="coffre")

from fastapi import Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from coffre.securite import agent_du_jeton, empreinte, evenement, nouveau_jeton
from coffre.stockage import stockage_depuis_environnement

logging.basicConfig(level=logging.INFO)

TAILLE_MAX = 5 * 1024 * 1024  # 5 Mo par document
DOCUMENTS_MAX = 10  # par dossier
# Types acceptés, reconnus par leurs premiers octets (« signature »), jamais par le nom du fichier
SIGNATURES = {b"%PDF-": ("pdf", "application/pdf"), b"\x89PNG\r\n\x1a\n": ("png", "image/png"), b"\xff\xd8\xff": ("jpg", "image/jpeg")}

app = FastAPI(title="Coffre Portelune", docs_url=None, redoc_url=None, openapi_url=None)
stockage = stockage_depuis_environnement()


@app.middleware("http")
async def entetes_de_securite(request: Request, call_next):
    reponse = await call_next(request)
    reponse.headers["X-Content-Type-Options"] = "nosniff"
    reponse.headers["X-Frame-Options"] = "DENY"
    reponse.headers["Cache-Control"] = "no-store"
    reponse.headers["Content-Security-Policy"] = "default-src 'none'; form-action 'self'; frame-ancestors 'none'"
    reponse.headers["Referrer-Policy"] = "no-referrer"
    return reponse


def maintenant() -> str:
    return datetime.now(timezone.utc).isoformat()


def lire_json(conteneur: str, nom: str) -> dict | None:
    donnees = stockage.lire(conteneur, nom)
    return json.loads(donnees) if donnees else None


def ecrire_json(conteneur: str, nom: str, objet: dict) -> None:
    stockage.ecrire(conteneur, nom, json.dumps(objet).encode(), "application/json")


def agent_connecte(request: Request, authorization: str = Header(default="")) -> str:
    jeton = authorization.removeprefix("Bearer ").strip()
    agent = agent_du_jeton(jeton) if jeton else None
    if not agent:
        evenement("authentification_refusee", chemin=request.url.path, ip=request.client.host if request.client else "")
        raise HTTPException(status_code=401, detail="Authentification requise")
    return agent


def dossier_de_l_agent(dossier_id: str, agent: str, request: Request) -> dict:
    dossier = lire_json("dossiers", f"dossiers/{dossier_id}.json") if _id_valide(dossier_id) else None
    if not dossier or dossier["agent"] != agent:
        # Même réponse si le dossier n'existe pas ou appartient à un autre agent : on ne révèle rien.
        evenement("acces_dossier_refuse", agent=agent, dossier=dossier_id, ip=request.client.host if request.client else "")
        raise HTTPException(status_code=404, detail="Dossier introuvable")
    return dossier


def _id_valide(valeur: str) -> bool:
    try:
        return str(uuid.UUID(valeur)) == valeur
    except ValueError:
        return False


@app.get("/health")
def health():
    return {"status": "ok", "version": os.environ.get("VERSION", "dev")}


# --- Agents ------------------------------------------------------------------


class NouveauDossier(BaseModel):
    candidat: str = Field(min_length=1, max_length=100)


class Decision(BaseModel):
    decision: str = Field(pattern="^(retenu|non_retenu)$")


@app.post("/api/dossiers", status_code=201)
def creer_dossier(demande: NouveauDossier, request: Request, agent: str = Depends(agent_connecte)):
    dossier_id = str(uuid.uuid4())
    jeton = nouveau_jeton()
    dossier = {
        "id": dossier_id,
        "agent": agent,
        "candidat": demande.candidat,
        "cree_le": maintenant(),
        "statut": "ouvert",
        "decide_le": None,
        "purge_le": None,
        "lien": empreinte(jeton),  # seule l'empreinte du lien est conservée
        "documents": [],
    }
    ecrire_json("dossiers", f"dossiers/{dossier_id}.json", dossier)
    ecrire_json("dossiers", f"liens/{empreinte(jeton)}.json", {"dossier": dossier_id})
    lien = str(request.base_url).rstrip("/") + f"/depot/{jeton}"
    return {"id": dossier_id, "candidat": demande.candidat, "lien_depot": lien}


@app.get("/api/dossiers")
def lister_dossiers(agent: str = Depends(agent_connecte)):
    dossiers = []
    for nom in stockage.lister("dossiers", "dossiers/"):
        d = lire_json("dossiers", nom)
        if d and d["agent"] == agent:
            dossiers.append({k: d[k] for k in ("id", "candidat", "statut", "cree_le", "decide_le")} | {"documents": len(d["documents"])})
    return dossiers


@app.get("/api/dossiers/{dossier_id}/documents")
def lister_documents(dossier_id: str, request: Request, agent: str = Depends(agent_connecte)):
    return dossier_de_l_agent(dossier_id, agent, request)["documents"]


@app.get("/api/dossiers/{dossier_id}/documents/{document_id}")
def telecharger(dossier_id: str, document_id: str, request: Request, agent: str = Depends(agent_connecte)):
    dossier = dossier_de_l_agent(dossier_id, agent, request)
    doc = next((d for d in dossier["documents"] if d["id"] == document_id), None)
    contenu = stockage.lire("documents", f"{dossier_id}/{document_id}") if doc else None
    if contenu is None:
        raise HTTPException(status_code=404, detail="Document introuvable")
    evenement("document_lu", agent=agent, dossier=dossier_id, document=document_id)
    return Response(
        content=contenu,
        media_type=doc["type_mime"],
        headers={"Content-Disposition": f'attachment; filename="{document_id}.{doc["extension"]}"'},
    )


@app.post("/api/dossiers/{dossier_id}/decision")
def decider(dossier_id: str, decision: Decision, request: Request, agent: str = Depends(agent_connecte)):
    dossier = dossier_de_l_agent(dossier_id, agent, request)
    if dossier["statut"] != "ouvert":
        raise HTTPException(status_code=409, detail="Décision déjà prise")
    dossier["statut"] = decision.decision
    dossier["decide_le"] = maintenant()
    ecrire_json("dossiers", f"dossiers/{dossier_id}.json", dossier)
    stockage.supprimer("dossiers", f"liens/{dossier['lien']}.json")  # le lien de dépôt ne marche plus
    return {"id": dossier_id, "statut": dossier["statut"], "suppression_dans_jours": 30}


# --- Candidats : dépôt par lien, sans compte ---------------------------------


def dossier_du_lien(jeton: str, request: Request) -> dict:
    index = lire_json("dossiers", f"liens/{empreinte(jeton)}.json") if len(jeton) < 100 else None
    dossier = lire_json("dossiers", f"dossiers/{index['dossier']}.json") if index else None
    if not dossier or dossier["statut"] != "ouvert":
        evenement("lien_depot_invalide", ip=request.client.host if request.client else "")
        raise HTTPException(status_code=404, detail="Lien invalide ou expiré")
    return dossier


PAGE_DEPOT = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Portelune – dépôt de documents</title></head>
<body><h1>Portelune – dépôt de vos justificatifs</h1><p>Dossier de {candidat}. Formats acceptés : PDF, PNG, JPEG (5 Mo maximum).</p>
<form method="post" enctype="multipart/form-data"><input type="file" name="fichier" required> <button type="submit">Déposer</button></form>
</body></html>"""


@app.get("/depot/{jeton}", response_class=HTMLResponse)
def page_depot(jeton: str, request: Request):
    dossier = dossier_du_lien(jeton, request)
    return PAGE_DEPOT.format(candidat=html.escape(dossier["candidat"]))


@app.post("/depot/{jeton}", status_code=201)
async def deposer(jeton: str, fichier: UploadFile, request: Request):
    dossier = dossier_du_lien(jeton, request)
    if len(dossier["documents"]) >= DOCUMENTS_MAX:
        raise HTTPException(status_code=409, detail="Nombre maximum de documents atteint")
    contenu = await fichier.read(TAILLE_MAX + 1)
    if len(contenu) > TAILLE_MAX:
        raise HTTPException(status_code=413, detail="Document trop volumineux (5 Mo maximum)")
    type_trouve = next((t for sig, t in SIGNATURES.items() if contenu.startswith(sig)), None)
    if not type_trouve:
        evenement("depot_type_refuse", dossier=dossier["id"])
        raise HTTPException(status_code=415, detail="Format refusé : PDF, PNG ou JPEG uniquement")
    extension, type_mime = type_trouve
    document_id = str(uuid.uuid4())
    stockage.ecrire("documents", f"{dossier['id']}/{document_id}", contenu, type_mime)
    dossier["documents"].append(
        {"id": document_id, "extension": extension, "type_mime": type_mime, "taille": len(contenu), "depose_le": maintenant()}
    )
    ecrire_json("dossiers", f"dossiers/{dossier['id']}.json", dossier)
    return JSONResponse({"message": "Document reçu, merci.", "document": document_id}, status_code=201)
