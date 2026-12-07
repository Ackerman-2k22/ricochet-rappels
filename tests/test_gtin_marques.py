"""Codes-barres (rappels.gtin) et marques (rappels.marques), sur des valeurs tirées des exports RappelConso et
Open Food Facts du 20 novembre 2026 (sauf mention contraire)."""

from rappels.gtin import gtin_valide, gtins_rappel
from rappels.marques import meme_marque, mots_marques, norm_marque

# ---------------------------------------------------------------- codes-barres


def test_gtin_premier_champ_seulement():
    # Les lots « 18070324 » et « 3013018233 » ont la longueur d'un code-barres
    assert gtins_rappel("3389190104482$18070324$date limite de consommation$2024-05-08$") == {
        "3389190104482"
    }
    assert gtins_rappel(
        "3266980029647$3013018233$date limite de consommation$2023-08-21$,"
        "3266980029647$3013018233$date limite de consommation$2023-08-22$"
    ) == {"3266980029647"}
    assert gtins_rappel("$1528$date de durabilité minimale$2025-11-30$") == set()


def test_gtin_colonne_seule():
    # Colonne gtin du jeu « trié par GTIN » (lue en entier, zéro de tête perdu)
    assert gtins_rappel("3474930202006") == {"3474930202006"}


def test_codes_internes_magasin_ecartes():
    # Fiche 2021-04-0217 : produits pesés, codes non uniques d'un magasin à l'autre
    assert not gtin_valide("2421006000000")
    assert not gtin_valide("0202222000000")
    assert gtins_rappel("2421006000000$lot n°109$date limite de consommation$2021-05-19$") == set()


def test_cle_de_controle():
    assert not gtin_valide("303868007502" + chr(0x09E8))  # 2 bengali : refusé
    assert gtin_valide("3038680075022")  # Open Food Facts, Delpierre
    assert not gtin_valide("3038680075023")
    assert gtin_valide("20016579")  # code à 8 chiffres (Lidl) : gardé


# ---------------------------------------------------------------- marques


def test_marques_inconnues():
    assert norm_marque("sans marque") == set()
    assert norm_marque("Sans Marque") == set()
    assert norm_marque("neutre") == set()
    assert norm_marque("/") == set()


def test_marques():
    assert norm_marque("u") == {"u"}  # Système U : une seule lettre, à garder
    assert norm_marque("Danette, Danone") == {"danette", "danone"}
    assert norm_marque("chêne d'argent") == {"chenedargent"}


def test_meme_marque():
    assert meme_marque(norm_marque("carrefour"), norm_marque("Carrefour Bio"))
    assert meme_marque(norm_marque("Danette, Danone"), norm_marque("danone"))
    # « u » est inclus dans « auchan », mais trop court pour que l'inclusion compte
    assert not meme_marque(norm_marque("u"), norm_marque("auchan"))
    assert not meme_marque(norm_marque("le gaulois"), norm_marque("corico"))


def test_mots_marques():
    # Mêmes clés que norm_marque ; mots sans articles pour Splink
    assert mots_marques("L'état du Volaillier, Sans marque") == {
        "letatduvolaillier": ["etat", "volaillier"]
    }
    assert mots_marques("Le Chef") == {"lechef": ["chef"]}


def test_meme_marque_avec_groupes_splink():
    # Paire réelle regroupée par Splink le 07/12/2026 (RappelConso / Open Food Facts)
    groupes = {"metzgermuller": "metzgermuller", "metzgermueller": "metzgermuller"}
    assert meme_marque({"metzgermuller"}, {"metzgermueller"}, groupes=groupes)
    assert not meme_marque({"metzgermuller"}, {"metzgermueller"}, groupes={})
