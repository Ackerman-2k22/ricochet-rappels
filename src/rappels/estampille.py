"""
Estampille sanitaire : lecture et clé canonique de l'usine. Seule implémentation du projet (CLAUDE.md §4),
réutilisée par le script de faisabilité, la couche silver et l'appariement.

Estampille française : FR + code INSEE de la commune (5 caractères) + établissement (3 chiffres).
Métropole : FR dd.ccc.eee (dd = 2 chiffres, 2A ou 2B). DOM : FR 97d.cc.eee (« fr 974.07.018 ce »).
Clé canonique : FR-DD-CCC-EEE, ou FR-97D-CC-EEE dans les DOM.
"""

import re

# re.ASCII partout : sans lui, \d accepte aussi les chiffres non latins (« fr-81-181-001-ec » écrit
# avec le 4 bengali, qui ressemble à un 8, existe dans Open Food Facts) et produirait des clés d'usine invalides.

SEP = r"[\s.,\-_]*"
RE_ESTAMPILLE = re.compile(
    rf"(?<![a-z])FR(?:ANCE)?{SEP}(?:(97\d){SEP}(\d{{2}})|(2A|2B|\d{{2}}){SEP}(\d{{3}})){SEP}(\d{{3}})(?!\d)",
    re.IGNORECASE | re.ASCII,
)
# Le même code sans « FR », seul dans le champ (« 28-177-002 ») : accepté dans RappelConso uniquement
RE_ESTAMPILLE_SANS_FR = re.compile(
    r"^\s*(\d{2})[\s.\-](\d{3})[\s.\-](\d{3})\s*(?:CE|UE)?\s*$", re.IGNORECASE | re.ASCII
)
RE_ESTAMPILLE_ETRANGERE = re.compile(
    r"(?<![a-z])(AT|BE|BG|CH|CY|CZ|DE|DK|EE|EL|ES|FI|GB|GR|HR|HU|IE|IT|LT|LU|LV|MT|NL|NO|PL|PT|RO|SE|SI|SK|UK)"
    r"[\s.\-_]*[A-Z]{0,4}[\s.\-_]*\d",
    re.IGNORECASE | re.ASCII,
)


def _cle(dom, commune_dom, dept, commune, etab):
    """Clé canonique, calculée sur les 8 caractères quel que soit le découpage écrit."""
    code = (dom + commune_dom if dom else dept.upper() + commune) + etab
    if code.startswith("97"):
        return f"FR-{code[:3]}-{code[3:5]}-{code[5:]}"
    return f"FR-{code[:2]}-{code[2:5]}-{code[5:]}"


def cles_usine(texte, sans_fr=False):
    """Estampilles françaises d'un texte. Avec sans_fr, accepte aussi un code seul écrit sans « FR »
    (à réserver au champ marque_salubrite de RappelConso). Plusieurs valeurs : séparées par « | »."""
    if not isinstance(texte, str) or not texte.strip():
        return set()
    cles = {_cle(*g) for g in RE_ESTAMPILLE.findall(texte)}
    if sans_fr:
        for partie in texte.split("|"):
            m = RE_ESTAMPILLE_SANS_FR.match(partie)
            if m:
                cles.add(_cle("", "", *m.groups()))
    return cles


def est_etrangere(texte):
    """Vrai si le texte porte une estampille d'un autre pays (« it 05 97 ec ») et aucune française."""
    return (
        isinstance(texte, str)
        and not cles_usine(texte, sans_fr=True)
        and bool(RE_ESTAMPILLE_ETRANGERE.search(texte))
    )
