"""
Télécharge dans data/bronze/off/ les instantanés Open Food Facts publiés en Releases du dépôt.

Seuls les fichiers absents (ou de taille différente) sont téléchargés. Avec --derniers N, seuls les
N instantanés les plus récents sont gardés en vue (mode léger). API GitHub publique : jeton facultatif (GITHUB_TOKEN).
"""

import argparse
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

DEPOT = "Ackerman-2k22/ricochet-rappels"


def instantanes():
    """[(nom du fichier, URL, taille)] des Releases off-*, du plus ancien au plus récent."""
    requete = urllib.request.Request(
        f"https://api.github.com/repos/{DEPOT}/releases?per_page=100",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ricochet-rappels/0.1"},
    )
    if jeton := os.environ.get("GITHUB_TOKEN"):  # fourni dans GitHub Actions, facultatif ailleurs
        requete.add_header("Authorization", f"Bearer {jeton}")
    with urllib.request.urlopen(requete, timeout=60) as reponse:
        releases = json.load(reponse)
    fichiers = [
        (a["name"], a["browser_download_url"], a["size"])
        for r in releases
        if r["tag_name"].startswith("off-")
        for a in r["assets"]
        if a["name"].startswith("off_") and a["name"].endswith(".parquet")
    ]
    return sorted(fichiers)


def telecharger(dossier, derniers=None):
    dossier.mkdir(parents=True, exist_ok=True)
    fichiers = instantanes()
    if derniers:
        fichiers = fichiers[-derniers:]
    for nom, url, taille in fichiers:
        cible = dossier / nom
        if cible.exists() and cible.stat().st_size == taille:
            print(f"{nom} : déjà présent")
            continue
        partiel = cible.with_suffix(".part")
        recuperer(url, partiel, taille)
        partiel.replace(cible)
        print(f"{nom} : téléchargé ({taille / 1e6:.0f} Mo)")


def recuperer(url, partiel, taille, essais=20):
    """Télécharge en reprenant là où la connexion a coupé (en-tête Range), jusqu'à `essais` fois."""
    for essai in range(1, essais + 1):
        deja = partiel.stat().st_size if partiel.exists() else 0
        if deja >= taille:
            return
        requete = urllib.request.Request(
            url, headers={"Range": f"bytes={deja}-", "User-Agent": "ricochet-rappels/0.1"}
        )
        try:
            with urllib.request.urlopen(requete, timeout=60) as reponse, partiel.open("ab") as f:
                if deja and reponse.status != 206:  # le serveur ignore Range : on repart de zéro
                    f.truncate(0)
                while bloc := reponse.read(1 << 20):
                    f.write(bloc)
        except (OSError, urllib.error.URLError) as erreur:
            print(f"  coupure à {deja / 1e6:.0f} Mo (essai {essai}/{essais}) : {erreur}")
            time.sleep(min(30, 2 * essai))
    if partiel.stat().st_size != taille:
        raise RuntimeError(f"{partiel.name} incomplet après {essais} essais")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dossier", default="data/bronze/off")
    ap.add_argument("--derniers", type=int, help="ne garder que les N instantanés les plus récents")
    a = ap.parse_args()
    telecharger(Path(a.dossier), a.derniers)


if __name__ == "__main__":
    main()
