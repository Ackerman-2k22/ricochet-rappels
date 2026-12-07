"""Listes « à surveiller » de la référence « toute l'usine » (rappels.listes). Sans appel réseau."""

import gzip
import json
from datetime import date

from rappels.listes import evenements, instantane_avant, liste

# Index réduit, inspiré de l'usine de référence FR-71-158-001 (instantané OFF du 30/11/2026)
PAR_USINE = {
    "FR-71-158-001": [
        ("3296560000872", "Filets", "Les Prêts à Cuisiner", ["lespretsacuisiner"]),
        ("2481125052156", "Poulet", "Fermier l'Ain", ["fermierlain"]),
        ("0238212015417", "Sans marque", "", []),
    ],
    "FR-01-001-001": [("3000000000002", "Autre", "Marque B", ["marqueb"])],
}
PAR_GTIN = {"3389190104482": {"FR-01-001-001"}}


def fiche(marque, estampille=None, identification=()):
    return {
        "numero_fiche": "2026-12-0001",
        "marque_produit": marque,
        "marque_salubrite": estampille,
        "identification_produits": list(identification),
    }


def marques(resultat):
    return sorted(p[2] for _, _, p in resultat)


def test_autres_marques_seulement():
    r = liste(fiche("les prêts a cuisiner", "fr 71.158.001 ce"), PAR_USINE, PAR_GTIN)
    assert marques(r) == ["Fermier l'Ain"]  # même marque et produit sans marque exclus
    assert {u for u, _, _ in r} == {"FR-71-158-001"}


def test_sans_marque_pas_de_liste():
    assert liste(fiche("sans marque", "fr 71.158.001 ce"), PAR_USINE, PAR_GTIN) == []


def test_produit_cite_dans_la_fiche_exclu():
    f = fiche("corico", "fr 71.158.001 ce", ["3296560000872$lot$date$2026-10-10$"])
    assert marques(liste(f, PAR_USINE, PAR_GTIN)) == ["Fermier l'Ain"]


def test_chemin_gtin():
    f = fiche("corico", None, ["3389190104482$18070324$date limite de consommation$2024-05-08$"])
    assert [(u, c) for u, c, _ in liste(f, PAR_USINE, PAR_GTIN)] == [("FR-01-001-001", "gtin")]


def test_instantane_strictement_anterieur():
    noms = ["off_2026-11-23.parquet", "off_2026-11-30.parquet"]
    assert instantane_avant(date(2026, 11, 30), noms) == "off_2026-11-23.parquet"
    assert instantane_avant(date(2026, 12, 1), noms) == "off_2026-11-30.parquet"
    assert instantane_avant(date(2026, 11, 23), noms) is None


def test_evenements_idempotents(tmp_path):
    bronze, listes = tmp_path / "bronze", tmp_path / "listes"
    (bronze / "date=2026-12-07").mkdir(parents=True)
    lignes = [
        {"numero_fiche": "2026-12-0001", "numero_version": 1, "categorie_produit": "alimentation",
         "date_publication": "2026-12-07T08:00:00+00:00", "_collecte_utc": "2026-12-07T09:00:00+00:00"},
        {"numero_fiche": "2026-12-0002", "numero_version": 1, "categorie_produit": "automobiles",
         "date_publication": "2026-12-07T08:00:00+00:00", "_collecte_utc": "2026-12-07T09:00:00+00:00"},
        {"numero_fiche": "2026-11-0099", "numero_version": 1, "categorie_produit": "alimentation",
         "date_publication": "2026-11-30T08:00:00+00:00", "_collecte_utc": "2026-11-30T09:00:00+00:00"},
    ]  # fmt: skip
    with gzip.open(bronze / "date=2026-12-07" / "r.jsonl.gz", "wt", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in lignes)
    a_traiter = [(r["numero_fiche"], j) for r, j in evenements(bronze, listes)]
    assert a_traiter == [
        ("2026-12-0001", date(2026, 12, 7))
    ]  # alimentaire et depuis le début du juge
    (listes / "2026-12-07").mkdir(parents=True)
    (listes / "2026-12-07" / "2026-12-0001.csv").write_text("x")
    assert list(evenements(bronze, listes)) == []
