"""Regroupement des paires Splink en groupes de marques (sans lancer Splink)."""

import pytest

pytest.importorskip("splink")
from rappels.matching.marques import composantes


def test_composantes_transitives_et_nom_stable():
    groupes = composantes([("fleurymichon", "fleurumichon"), ("fleurumichon", "fleurmichon")])
    assert set(groupes.values()) == {"fleurmichon"}  # la clé la plus courte nomme le groupe
    assert set(groupes) == {"fleurymichon", "fleurumichon", "fleurmichon"}


def test_composantes_separees():
    groupes = composantes([("grandfrais", "grandfrai"), ("lechef", "chef")])
    assert groupes["grandfrais"] == "grandfrai" and groupes["lechef"] == "chef"


def test_forme_representative_independante_de_l_ordre(tmp_path):
    # Deux écritures de la même clé : le résultat ne doit pas dépendre de l'ordre de lecture
    import duckdb

    from rappels.matching.marques import fiches_marques

    for i, ordre in enumerate([("L'état du Volaillier", "Letat du volaillier"), ("Letat du volaillier", "L'état du Volaillier")]):  # fmt: skip
        base = tmp_path / f"b{i}.duckdb"
        con = duckdb.connect(str(base))
        con.execute("CREATE TABLE silver_off_produits (brands VARCHAR, usines VARCHAR[])")
        con.executemany(
            "INSERT INTO silver_off_produits VALUES (?, ['FR-53-014-002'])", [[t] for t in ordre]
        )
        con.execute(
            "CREATE TABLE silver_rappels (numero_fiche VARCHAR, numero_version INT, marque_produit VARCHAR)"
        )
        con.execute(
            "CREATE TABLE silver_rappels_usines (numero_fiche VARCHAR, numero_version INT, usine VARCHAR)"
        )
        con.close()
        df = fiches_marques(base)
        assert df.loc[df.cle == "letatduvolaillier", "mots"].iloc[0] == ["etat", "volaillier"]
