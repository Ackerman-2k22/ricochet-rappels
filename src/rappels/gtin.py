"""
Codes-barres (GTIN) : validation et lecture dans les fiches RappelConso. Seule implémentation du projet.
"""

import re

# Dans identification_produits, chaque produit s'écrit « GTIN$lot$type de date$date$… »
RE_GTIN_IDENTIFICATION = re.compile(r"(?:^|[,|])\s*(\d{8,14})\s*\$", re.ASCII)


def gtin_valide(code):
    """Clé de contrôle GS1 juste, et pas un code interne au magasin : les codes à 12 ou 13 chiffres
    commençant par 2, 02 ou 04 désignent des produits pesés en rayon, pas uniques d'un magasin à l'autre."""
    if not (code.isascii() and code.isdigit() and 8 <= len(code) <= 14):
        return False
    g = code.zfill(14)
    somme = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(g[:-1]))
    if (10 - somme % 10) % 10 != int(g[-1]):
        return False
    return len(code) <= 8 or not g[1:].startswith(("2", "02", "04"))


def gtins_rappel(texte):
    """Codes-barres valides d'un champ RappelConso, sans zéros de tête. Dans identification_produits,
    seul le premier champ de chaque produit est un code-barres : les suivants sont le lot et les dates."""
    if not isinstance(texte, str):
        return set()
    if "$" in texte:
        codes = RE_GTIN_IDENTIFICATION.findall(texte)
    else:
        codes = re.findall(r"(?<!\d)\d{8,14}(?!\d)", texte, re.ASCII)
    return {c.lstrip("0") for c in codes if gtin_valide(c)}
