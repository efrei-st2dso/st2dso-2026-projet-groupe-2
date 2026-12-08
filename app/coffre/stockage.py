"""Stockage des dossiers et des documents.

Deux implémentations avec les mêmes méthodes :
- StockageLocal : un dossier sur le disque, pour les tests et le poste du développeur ;
- StockageBlob : Azure Blob Storage, en production, avec l'identité managée de l'application
  (aucune clé de compte de stockage : voir decisions.md, décision 2).
"""
import os
from pathlib import Path


class StockageLocal:
    def __init__(self, racine: str):
        self.racine = Path(racine)

    def _chemin(self, conteneur: str, nom: str) -> Path:
        chemin = (self.racine / conteneur / nom).resolve()
        if self.racine.resolve() not in chemin.parents:
            raise ValueError("chemin refusé")
        return chemin

    def ecrire(self, conteneur: str, nom: str, donnees: bytes, type_mime: str = "application/octet-stream") -> None:
        chemin = self._chemin(conteneur, nom)
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_bytes(donnees)

    def lire(self, conteneur: str, nom: str) -> bytes | None:
        chemin = self._chemin(conteneur, nom)
        return chemin.read_bytes() if chemin.is_file() else None

    def supprimer(self, conteneur: str, nom: str) -> None:
        chemin = self._chemin(conteneur, nom)
        if chemin.is_file():
            chemin.unlink()

    def lister(self, conteneur: str, prefixe: str = "") -> list[str]:
        base = self.racine / conteneur
        if not base.is_dir():
            return []
        noms = [p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()]
        return sorted(n for n in noms if n.startswith(prefixe))


class StockageBlob:
    def __init__(self, url_compte: str):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        # DefaultAzureCredential utilise l'identité managée de la Container App (variable AZURE_CLIENT_ID).
        self.service = BlobServiceClient(account_url=url_compte, credential=DefaultAzureCredential())

    def ecrire(self, conteneur: str, nom: str, donnees: bytes, type_mime: str = "application/octet-stream") -> None:
        from azure.storage.blob import ContentSettings

        self.service.get_blob_client(conteneur, nom).upload_blob(
            donnees, overwrite=True, content_settings=ContentSettings(content_type=type_mime)
        )

    def lire(self, conteneur: str, nom: str) -> bytes | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return self.service.get_blob_client(conteneur, nom).download_blob().readall()
        except ResourceNotFoundError:
            return None

    def supprimer(self, conteneur: str, nom: str) -> None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            self.service.get_blob_client(conteneur, nom).delete_blob()
        except ResourceNotFoundError:
            pass

    def lister(self, conteneur: str, prefixe: str = "") -> list[str]:
        client = self.service.get_container_client(conteneur)
        return sorted(b.name for b in client.list_blobs(name_starts_with=prefixe or None))


def stockage_depuis_environnement():
    url = os.environ.get("STOCKAGE_URL")
    if url:
        return StockageBlob(url)
    return StockageLocal(os.environ.get("STOCKAGE_LOCAL", "/tmp/coffre"))
