"""
Listes « à surveiller » de la référence « toute l'usine » (docs/protocole.md §5 et §6).

Pour chaque fiche alimentaire publiée depuis le début du juge vivant, la liste contient tous les produits
Open Food Facts d'autres marques rattachés aux mêmes usines, d'après l'instantané le plus récent
**strictement antérieur** au jour de publication. Un fichier CSV par fiche, dans
data/listes/reference/AAAA-MM-JJ/ ; l'horodatage du commit fait foi pour le juge vivant.

Idempotent : une fiche qui a déjà sa liste n'est pas retraitée. Une fiche sans candidat reçoit une liste
vide (en-tête seul), pour garder la trace de l'événement.
"""

import argparse
import csv
import gzip
import json
import re
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from rappels.collect import off_releases
from rappels.estampille import cles_usine
from rappels.gtin import gtin_valide, gtins_rappel
from rappels.marques import meme_marque, norm_marque

DEBUT_JUGE = date(2026, 12, 7)
PARIS = ZoneInfo("Europe/Paris")
COLONNES = [
    "numero_fiche",
    "jour_publication",
    "usine",
    "chemin",
    "instantane_off",
    "code",
    "nom_produit",
    "marques_produit",
]


def jour_paris(iso):
    return datetime.fromisoformat(iso).astimezone(PARIS).date()


def fichier_liste(dossier, fiche, jour):
    return dossier / jour.isoformat() / f"{re.sub(r'[^0-9A-Za-z_-]', '_', fiche)}.csv"


def evenements(bronze, dossier, debut=DEBUT_JUGE):
    """Première version connue de chaque fiche alimentaire publiée depuis `debut`, sans liste."""
    fiches = {}
    for f in sorted(bronze.glob("date=*/*.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as g:
            for ligne in g:
                r = json.loads(ligne)
                if r.get("categorie_produit") != "alimentation":
                    continue
                connue = fiches.get(r["numero_fiche"])
                if connue is None or r["_collecte_utc"] < connue["_collecte_utc"]:
                    fiches[r["numero_fiche"]] = r
    for r in sorted(fiches.values(), key=lambda r: (r["date_publication"], r["numero_fiche"])):
        jour = jour_paris(r["date_publication"])
        if jour >= debut and not fichier_liste(dossier, r["numero_fiche"], jour).exists():
            yield r, jour


def charger_instantane(chemin):
    """Index usine → produits, et GTIN → usines, pour un instantané Parquet."""
    import duckdb

    lignes = duckdb.execute(
        """SELECT coalesce(code, ''), product_name, brands,
                  coalesce(emb_codes, '') || ' ' || coalesce(emb_codes_tags, '')
           FROM read_parquet(?) WHERE coalesce(emb_codes, emb_codes_tags) IS NOT NULL""",
        [str(chemin)],
    ).fetchall()
    par_usine, par_gtin = {}, {}
    for code, nom, marques, emb in lignes:
        usines = cles_usine(emb)
        produit = (code, nom or "", marques or "", norm_marque(marques))
        for u in usines:
            par_usine.setdefault(u, []).append(produit)
        if usines and gtin_valide(code):
            par_gtin[code.lstrip("0")] = usines
    return par_usine, par_gtin


def liste(fiche, par_usine, par_gtin):
    """[(usine, chemin, produit)] : produits d'autres marques des usines citées par la fiche."""
    marques = norm_marque(fiche.get("marque_produit"))
    if not marques:  # sans marque connue : pas d'événement (règle du 07/12/2026)
        return []
    gtins = gtins_rappel(",".join(fiche.get("identification_produits") or []))
    usines = {u: "estampille" for u in cles_usine(fiche.get("marque_salubrite"), sans_fr=True)}
    for g in sorted(gtins):
        for u in par_gtin.get(g, ()):
            usines.setdefault(u, "gtin")
    sortie = []
    for u, chemin in sorted(usines.items()):
        for p in sorted(par_usine.get(u, [])):
            code, _, _, marques_p = p
            if marques_p and not meme_marque(marques_p, marques) and code.lstrip("0") not in gtins:
                sortie.append((u, chemin, p))
    return sortie


def instantane_avant(jour, disponibles):
    """Nom de l'instantané le plus récent strictement antérieur au jour, ou None."""
    avant = [n for n in disponibles if date.fromisoformat(n[4:14]) < jour]
    return max(avant) if avant else None


def publier(bronze, dossier, dossier_off, debut=DEBUT_JUGE):
    a_traiter = list(evenements(bronze, dossier, debut))
    if not a_traiter:
        return 0
    publies = {nom: (url, taille) for nom, url, taille in off_releases.instantanes()}
    index = {}
    for fiche, jour in a_traiter:
        nom = instantane_avant(jour, publies)
        if nom is None:
            print(f"{fiche['numero_fiche']} : aucun instantané antérieur au {jour}, ignorée")
            continue
        if nom not in index:
            fichier_off = dossier_off / nom
            if not (fichier_off.exists() and fichier_off.stat().st_size == publies[nom][1]):
                dossier_off.mkdir(parents=True, exist_ok=True)
                partiel = fichier_off.with_suffix(".part")
                off_releases.recuperer(publies[nom][0], partiel, publies[nom][1])
                partiel.replace(fichier_off)
            index[nom] = charger_instantane(fichier_off)
        produits = liste(fiche, *index[nom])
        cible = fichier_liste(dossier, fiche["numero_fiche"], jour)
        cible.parent.mkdir(parents=True, exist_ok=True)
        with cible.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(COLONNES)
            for u, chemin, (code, nom_p, marques_p, _) in produits:
                w.writerow(
                    [fiche["numero_fiche"], jour, u, chemin, nom[4:14], code, nom_p, marques_p]
                )
        print(f"{fiche['numero_fiche']} ({jour}) : {len(produits)} produit(s) à surveiller")
    return len(a_traiter)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bronze", default="data/bronze/rappels")
    ap.add_argument("--dossier", default="data/listes/reference")
    ap.add_argument("--off", default="data/bronze/off")
    a = ap.parse_args()
    n = publier(Path(a.bronze), Path(a.dossier), Path(a.off))
    print(f"{n} fiche(s) traitée(s)." if n else "Aucune nouvelle fiche à traiter.")


if __name__ == "__main__":
    main()
