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
