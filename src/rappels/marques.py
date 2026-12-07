"""
Marques : clés normalisées et comparaison tolérante. Seule implémentation du projet.

Les fautes de frappe (« etal du volailler » / « l'état du volaillier ») sont regroupées par Splink
(rappels.matching.marques) dans data/referentiels/marques_groupes.csv : meme_marque en tient compte.
"""

import csv
import re
import unicodedata
from functools import cache
from pathlib import Path

MARQUES_INCONNUES = {"sans", "neutre", "aucune", "nc", "na", "nonapplicable", "inconnue", "vrac"}
MOTS_VIDES = {"le", "la", "les", "l", "de", "du", "des", "d", "et", "au", "aux", "a", "the"}
FICHIER_GROUPES = (
    Path(__file__).resolve().parents[2] / "data" / "referentiels" / "marques_groupes.csv"
)


def sans_accents(texte):
    return unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()


def norm_marque(texte):
    """Marques d'un champ « A, B » → clés sans accents ni ponctuation. « Sans marque » → aucune clé."""
    if not isinstance(texte, str):
        return set()
    out = set()
    for m in re.split(r"[,;/|]", texte):
        m = re.sub(r"[^a-z0-9]", "", sans_accents(m))
        if m and m not in MARQUES_INCONNUES and "sansmarque" not in m:
            out.add(m)
    return out


def mots_marques(texte):
    """{clé de marque : mots sans mots vides} pour un champ « A, B ». Mêmes clés que norm_marque."""
    if not isinstance(texte, str):
        return {}
    out = {}
    for m in re.split(r"[,;/|]", texte):
        mots = re.findall(r"[a-z0-9]+", sans_accents(m))
        cle = "".join(mots)
        if cle and cle not in MARQUES_INCONNUES and "sansmarque" not in cle:
            out[cle] = [w for w in mots if w not in MOTS_VIDES] or mots
    return out


@cache
def groupes_marques(fichier=FICHIER_GROUPES):
    """{clé de marque : groupe} issu de Splink ; vide si le fichier n'existe pas."""
    if not Path(fichier).exists():
        return {}
    with open(fichier, encoding="utf-8", newline="") as f:
        return {ligne["cle"]: ligne["groupe"] for ligne in csv.DictReader(f)}


def meme_marque(a, b, groupes=None):
    """Deux ensembles de marques se recoupent : même clé, inclusion (« carrefour », « carrefourbio »)
    ou même groupe Splink (« etalduvolailler », « letatduvolaillier »)."""
    groupes = groupes_marques() if groupes is None else groupes
    return any(
        x == y
        or (min(len(x), len(y)) >= 4 and (x in y or y in x))
        or groupes.get(x, x) == groupes.get(y, y)
        for x in a
        for y in b
    )
