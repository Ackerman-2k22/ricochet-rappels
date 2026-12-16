"""Règles d'alerte du workflow santé (rappels.sante), sur des données construites. Sans appel réseau."""

from datetime import UTC, date, datetime

from rappels.sante import bilan, indicateurs, semaines_sans_instantane

MAINTENANT = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)  # un mercredi
GITHUB_OK = {"workflows_inactifs": [], "derniere_collecte_utc": "2026-12-16T01:10:00+00:00", "ci_main": "success"}  # fmt: skip
INSTANTANES = [date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 15)]


def fiche(numero, publication, collecte=None, version=1, **champs):
    return {"numero_fiche": numero, "numero_version": version, "date_publication": publication,
            "_collecte_utc": collecte or publication, "categorie_produit": "alimentation", **champs}  # fmt: skip


def calcul(bronze_fiches, api, github=GITHUB_OK, instantanes=INSTANTANES, sans_liste=()):
    bronze = {(f["numero_fiche"], f["numero_version"]): f for f in bronze_fiches}
    ind = indicateurs(bronze, api, list(sans_liste), instantanes, github, MAINTENANT)
    return ind, {p.cle: p.gravite for p in bilan(ind, MAINTENANT.date())}


def test_tout_va_bien():
    f = fiche("2026-12-0101", "2026-12-15T09:00:00+00:00", "2026-12-15T20:00:00+00:00",
              marque_salubrite="fr 71.158.001 ce")  # fmt: skip
    ind, problemes = calcul([f], [f])
    assert problemes == {}
    assert ind["delai_collecte_median_h_7j"] == 11.0
    assert ind["part_estampilles_lues_30j"] == 1.0


def test_collecte_arretee():
    github = {**GITHUB_OK, "derniere_collecte_utc": "2026-12-14T08:00:00+00:00"}  # 48 h
    _, problemes = calcul([], [], github=github)
    assert problemes == {"collecte-arretee": "alerte"}


def test_fiche_manquante_apres_36_h_seulement():
    recente = fiche("2026-12-0102", "2026-12-15T20:00:00+00:00")  # 12 h
    ancienne = fiche("2026-12-0103", "2026-12-14T08:00:00+00:00")  # 48 h
    ind, problemes = calcul([], [recente, ancienne])
    assert ind["fiches_manquantes"] == ["2026-12-0103"]
    assert problemes == {"fiches-manquantes": "alerte"}


def test_nouvelle_version_pas_une_alerte():
    v1 = fiche("2026-11-0050", "2026-11-20T08:00:00+00:00")
    v2 = {**v1, "numero_version": 2}
    ind, problemes = calcul([v1], [v2])
    assert ind["versions_modifiees_en_attente"] == 1 and problemes == {}


def test_fiche_retiree_a_revoir():
    # Fiche réelle retirée de RappelConso (constatée le 07/12/2026)
    _, problemes = calcul([fiche("2026-11-0149", "2026-11-21T16:40:51+00:00")], [])
    assert problemes == {"fiche-retiree-2026-11-0149": "revue"}


def test_workflow_desactive_et_ci_en_echec():
    github = {**GITHUB_OK, "workflows_inactifs": ["snapshot_off.yml"], "ci_main": "failure"}
    _, problemes = calcul([], [], github=github)
    assert problemes == {"workflow-inactif-snapshot_off.yml": "alerte", "ci-main": "alerte"}


def test_liste_manquante():
    _, problemes = calcul([], [], sans_liste=["2026-12-0104"])
    assert problemes == {"listes-manquantes": "alerte"}


def test_instantane_de_la_semaine():
    # Mercredi 16/12, semaine 2026-W51 sans instantané : alerte, la semaine peut encore être sauvée
    _, problemes = calcul([], [], instantanes=INSTANTANES[:-1])
    assert problemes == {"instantane-2026-W51": "alerte"}


def test_semaines_perdues_et_en_cours():
    dates = [date(2026, 11, 19), date(2026, 12, 7)]  # W47 et W50 ; W48 et W49 manquent
    assert semaines_sans_instantane(dates, date(2026, 12, 16)) == (["2026-W48", "2026-W49"], True)
    assert semaines_sans_instantane(INSTANTANES, date(2026, 12, 16)) == ([], False)
    assert semaines_sans_instantane([], date(2026, 12, 16)) == ([], True)


def test_republication_une_seule_revue():
    # Cas réel : fiche du 03/12/2026 retirée, republiée le 10/12 sous un autre numéro
    ancienne = fiche("2026-12-0015", "2026-12-03T08:20:00+00:00",
                     marque_produit="la ferme d'aurélie", libelle="plats cuisinés de volaille")  # fmt: skip
    nouvelle = fiche("2026-12-0115", "2026-12-10T09:00:00+00:00",
                     marque_produit="la ferme d'aurélie", libelle="plats cuisinés de volaille")  # fmt: skip
    ind, problemes = calcul([ancienne, nouvelle], [nouvelle])
    assert ind["fiches_republiees"] == ["2026-12-0015 → 2026-12-0115"]
    assert ind["fiches_retirees"] == []
    assert problemes == {"republications": "revue"}


def test_retiree_hors_alimentation_ignoree():
    _, problemes = calcul([{**fiche("2026-10-0293", "2026-10-30T08:16:00+00:00"),
                            "categorie_produit": "hygiène-beauté"}], [])  # fmt: skip
    assert problemes == {}
