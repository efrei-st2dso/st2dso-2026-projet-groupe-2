"""Détection de dérive (menace E5) avec une identité en lecture seule.

Compare les réglages de sécurité de chaque ressource telle qu'elle existe dans Azure
avec l'état Terraform (ce que le code a déployé). Toute différence est une dérive :
quelqu'un a modifié la production hors du pipeline.

    python3 derive.py etat.json

Code de sortie : 0 = aucune dérive, 2 = dérive détectée (détails sur la sortie standard).
"""
import json
import subprocess
import sys


def az(*args):
    sortie = subprocess.run(["az", *args, "-o", "json"], check=True, capture_output=True, text=True).stdout
    return json.loads(sortie) if sortie.strip() else None


def chemin(objet, *cles):
    for cle in cles:
        if objet is None:
            return None
        objet = objet[cle] if isinstance(cle, int) else objet.get(cle)
    return objet


# Pour chaque type : (nom lisible, valeur dans l'état Terraform, valeur dans Azure)
CONTROLES = {
    "azurerm_storage_account": [
        ("TLS minimum", lambda e: e["min_tls_version"], lambda a: chemin(a, "properties", "minimumTlsVersion")),
        ("HTTPS seul", lambda e: e["https_traffic_only_enabled"], lambda a: chemin(a, "properties", "supportsHttpsTrafficOnly")),
        ("accès public aux conteneurs", lambda e: e["allow_nested_items_to_be_public"], lambda a: chemin(a, "properties", "allowBlobPublicAccess")),
        ("clés partagées", lambda e: e["shared_access_key_enabled"], lambda a: chemin(a, "properties", "allowSharedKeyAccess")),
    ],
    "azurerm_storage_container": [
        ("accès public", lambda e: "None" if e["container_access_type"] == "private" else e["container_access_type"].capitalize(),
         lambda a: chemin(a, "properties", "publicAccess")),
    ],
    "azurerm_container_registry": [
        ("compte administrateur", lambda e: e["admin_enabled"], lambda a: chemin(a, "properties", "adminUserEnabled")),
        ("accès anonyme", lambda e: e.get("anonymous_pull_enabled", False), lambda a: chemin(a, "properties", "anonymousPullEnabled") or False),
    ],
    "azurerm_container_app": [
        ("image", lambda e: e["template"][0]["container"][0]["image"], lambda a: chemin(a, "properties", "template", "containers", 0, "image")),
        ("HTTP non chiffré", lambda e: e["ingress"][0]["allow_insecure_connections"], lambda a: chemin(a, "properties", "configuration", "ingress", "allowInsecure")),
    ],
    "azurerm_container_app_job": [
        ("image", lambda e: e["template"][0]["container"][0]["image"], lambda a: chemin(a, "properties", "template", "containers", 0, "image")),
    ],
}


def ressources(module):
    yield from module.get("resources", [])
    for enfant in module.get("child_modules", []):
        yield from ressources(enfant)


def main():
    etat = json.load(open(sys.argv[1], encoding="utf-8"))
    gerees = [r for r in ressources(etat["values"]["root_module"]) if r["mode"] == "managed"]
    derives = []

    for r in gerees:
        valeurs = r["values"]
        if r["type"] in CONTROLES:
            reel = az("resource", "show", "--ids", valeurs["id"])
            for nom, attendu, constate in CONTROLES[r["type"]]:
                if attendu(valeurs) != constate(reel):
                    derives.append(f"{r['address']} : {nom} = {constate(reel)!r} au lieu de {attendu(valeurs)!r}")
            if "tags" in valeurs and (valeurs.get("tags") or {}) != (reel.get("tags") or {}):
                derives.append(f"{r['address']} : étiquettes {reel.get('tags') or {}} au lieu de {valeurs.get('tags') or {}}")

    # Droits d'accès : un rôle ajouté ou retiré à la main sur une ressource du projet est une dérive grave
    attendus = {r["values"]["id"].lower() for r in gerees if r["type"] == "azurerm_role_assignment"}
    existants = set()
    for r in gerees:
        if r["type"] in ("azurerm_storage_account", "azurerm_container_registry"):
            portee = r["values"]["id"]
            for ra in az("role", "assignment", "list", "--scope", portee) or []:
                if ra["scope"].lower() != portee.lower():
                    continue  # rôle hérité du resource group (identités du formateur)
                existants.add(ra["id"].lower())
                if ra["id"].lower() not in attendus:
                    derives.append(f"rôle ajouté hors du code : « {ra['roleDefinitionName']} » sur {portee.rsplit('/', 1)[-1]} pour {ra.get('principalType')} {ra['principalId']}")
    for manquant in sorted(attendus - existants):
        derives.append(f"rôle supprimé hors du code : {manquant}")

    print(f"{len(gerees)} ressources contrôlées")
    if derives:
        print("DÉRIVE DÉTECTÉE :")
        for d in derives:
            print(f"  - {d}")
        sys.exit(2)
    print("Aucune dérive : la production correspond au code.")


if __name__ == "__main__":
    main()
