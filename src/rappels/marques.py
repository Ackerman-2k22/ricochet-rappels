"""
Marques : clés normalisées et comparaison tolérante. Seule implémentation du projet.
Les fautes de frappe (« etal du volailler » / « l'état du volaillier ») relèvent de Splink.
"""

import re
import unicodedata

MARQUES_INCONNUES = {"sans", "neutre", "aucune", "nc", "na", "nonapplicable", "inconnue", "vrac"}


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


def meme_marque(a, b):
    """Deux ensembles de marques se recoupent, à l'inclusion près (« carrefour », « carrefourbio »)."""
    return any(x == y or (min(len(x), len(y)) >= 4 and (x in y or y in x)) for x in a for y in b)
