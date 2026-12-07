"""Estampilles (src/rappels/estampille.py), sur des valeurs tirées des exports RappelConso et
Open Food Facts du 20 novembre 2026 (sauf mention contraire)."""

import pytest

from rappels.estampille import cles_usine, est_etrangere

# ---------------------------------------------------------------- estampilles


@pytest.mark.parametrize(
    "texte",
    [
        "FR 71.158.001 CE",  # variantes de CLAUDE.md §4
        "fr-71-158-001-ce",
        "FR71158001",
        "fr 71 158 001 ce",
        "FR 71.158.001 EC",  # suffixe utilisé par Open Food Facts
    ],
)
def test_exemple_de_reference(texte):
    assert cles_usine(texte) == {"FR-71-158-001"}


@pytest.mark.parametrize(
    "texte, cle",
    [
        ("fr 68 294 003 ce", "FR-68-294-003"),
        ("fr.25.056.058.ce", "FR-25-056-058"),
        ("fr 74-211-060 ce", "FR-74-211-060"),
        ("fr 29,026,502 ue", "FR-29-026-502"),
        ("france 34-108 534 ce", "FR-34-108-534"),
        ("fr23.117.001ce/ue", "FR-23-117-001"),  # Chavegrand, fiche U du 9 août 2025
        ("fr2b.120.020 ce", "FR-2B-120-020"),
        ("fr 2b033 025 ce", "FR-2B-033-025"),
        ("fr-2b-318-003-ce", "FR-2B-318-003"),
        ("FR 85.215.001 EC", "FR-85-215-001"),  # Open Food Facts, emb_codes
        ("fr-85-215-001-ec", "FR-85-215-001"),  # Open Food Facts, emb_codes_tags
    ],
)
def test_estampilles_reelles(texte, cle):
    assert cles_usine(texte) == {cle}


@pytest.mark.parametrize(
    "texte",
    [
        "fr 974.07.018 ce",
        "fr 974-07-018 ce",
        "fr 974 07 018 ce",
        "FR 97.407.018",  # découpage métropolitain d'un code DOM (construit) : même clé
    ],
)
def test_dom(texte):
    assert cles_usine(texte) == {"FR-974-07-018"}


def test_plusieurs_estampilles_dans_un_champ():
    texte = "FR 23.004.023 EC,EMB 23004D | fr 71.158.001 ce"
    assert cles_usine(texte) == {"FR-23-004-023", "FR-71-158-001"}


def test_forme_sans_fr_seulement_si_demandee():
    assert cles_usine("28-177-002") == set()
    assert cles_usine("28-177-002", sans_fr=True) == {"FR-28-177-002"}
    assert cles_usine("09.289.001ce", sans_fr=True) == {"FR-09-289-001"}


@pytest.mark.parametrize(
    "texte",
    [
        "fr 42 165 0006 ue",  # 4 chiffres d'établissement : non lu, plutôt que tronqué
        "fr 12.264.04 ue",
        "fr-412-008 ce",
        "pl 04.621.801 we",  # estampille polonaise de même forme
        "it 05 97 ec",
        "EMB 71158",  # code emballeur, pas une estampille
        "estampille sanitaire",
    ],
)
def test_rejets(texte):
    assert cles_usine(texte, sans_fr=True) == set()


@pytest.mark.parametrize("texte", ["it 05 97 ec", "be kf 104259", "pl 04.621.801 we", "uk 6238 ec"])
def test_etrangeres(texte):
    assert est_etrangere(texte)


@pytest.mark.parametrize(
    "texte", ["fr 71.158.001 ce", "28-177-002", "estampille sanitaire", "", None]
)
def test_pas_etrangeres(texte):
    assert not est_etrangere(texte)


QUATRE_BENGALI = chr(0x09EA)  # chiffre accepté par \d sans re.ASCII


@pytest.mark.parametrize(
    "texte, cles",
    [
        # Saisies réelles d'Open Food Facts (instantané du 30/11/2026)
        (f"fr-{QUATRE_BENGALI}9-069-001-ec", set()),
        (f"fr-{QUATRE_BENGALI}1-181-001-ec,fr-61-181-001-ec", {"FR-61-181-001"}),
    ],
)
def test_chiffres_non_latins_ignores(texte, cles):
    assert cles_usine(texte) == cles
