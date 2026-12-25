"""Règles d'alerte du workflow santé (rappels.sante), sur des données construites. Sans appel réseau."""

from datetime import UTC, date, datetime

from rappels import sante
from rappels.sante import MARQUEUR_ELEMENTS, Probleme, bilan, indicateurs, semaines_sans_instantane

MAINTENANT = datetime(2026, 12, 16, 8, 0, tzinfo=UTC)  # un mercredi
GITHUB_OK = {"workflows_inactifs": [], "derniere_collecte_utc": "2026-12-16T01:10:00+00:00", "ci_main": "success"}  # fmt: skip
INSTANTANES = [date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 15)]


def fiche(numero, publication, collecte=None, version=1, **champs):
    return {"numero_fiche": numero, "numero_version": version, "date_publication": publication,
            "_collecte_utc": collecte or publication, "categorie_produit": "alimentation", **champs}  # fmt: skip


# Rappel alimentaire récent (12 h) ajouté à l'API, pour que seule la règle testée se déclenche
TEMOIN = fiche(
    "2026-12-0199", "2026-12-15T20:00:00+00:00", marque_produit="témoin", libelle="témoin"
)


def calcul(
    bronze_fiches, api, github=GITHUB_OK, instantanes=INSTANTANES, sans_liste=(), temoin=True
):
    bronze = {(f["numero_fiche"], f["numero_version"]): f for f in bronze_fiches}
    api = [*api, TEMOIN] if temoin else api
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


def test_aucun_rappel_alimentaire_depuis_4_jours():
    # Cas réel : dernier rappel alimentaire le 14/12/2026, puis rien jusqu'au 21/12 hors autres catégories
    alim = fiche("2026-12-0162", "2026-12-11T08:00:00+00:00")  # 5 jours avant MAINTENANT
    autres = [{**fiche(f"2026-12-017{i}", "2026-12-14T16:30:00+00:00"), "categorie_produit": c}
              for i, c in enumerate(["maison-habitat", "hygiène-beauté", "maison-habitat"])]  # fmt: skip
    ind, problemes = calcul([alim, *autres], [alim, *autres], temoin=False)
    assert ind["jours_sans_rappel_alimentaire"] == 5.0
    assert ind["categories_depuis_dernier_rappel_alimentaire"] == [
        "maison-habitat (2)",
        "hygiène-beauté (1)",
    ]
    assert problemes == {"rappels-alimentaires-absents": "alerte"}


def test_trois_jours_sans_rappel_alimentaire_normal():
    alim = fiche("2026-12-0162", "2026-12-13T08:00:00+00:00")  # 3 jours : un long week-end
    ind, problemes = calcul([alim], [alim], temoin=False)
    assert ind["jours_sans_rappel_alimentaire"] == 3.0 and problemes == {}


def test_categorie_alimentation_disparue():
    # Si RappelConso renommait la catégorie, l'API n'aurait plus aucune fiche « alimentation »
    f = {**fiche("2026-12-0101", "2026-12-15T09:00:00+00:00"), "categorie_produit": "aliments"}
    ind, problemes = calcul([f], [f], temoin=False)
    assert ind["jours_sans_rappel_alimentaire"] is None
    assert ind["categories_depuis_dernier_rappel_alimentaire"] == ["aliments (1)"]
    assert "rappels-alimentaires-absents" in problemes


# ---------------------------------------------------------------- issues (API GitHub simulée)


def faux_github(monkeypatch, issues, commentaires):
    """Remplace api_github : issues et commentaires donnés, appels en écriture enregistrés."""
    ecrits = []

    def api(chemin, methode="GET", corps=None):
        if methode != "GET":
            ecrits.append((methode, chemin, corps))
            return {}
        if not chemin.endswith("page=1"):
            return []
        if chemin.startswith("/issues?state="):
            etat = chemin.split("state=")[1].split("&")[0]
            return [i for i in issues if i["state"] == etat]
        numero = int(chemin.split("/")[2])
        return commentaires.get(numero, [])

    monkeypatch.setattr(sante, "api_github", api)
    return ecrits


def issue(numero, cle, etat="open", corps=""):
    return {"number": numero, "title": f"[santé] {cle}", "state": etat,
            "body": f"{corps}\n\n{sante.MARQUEUR.format(cle)}"}  # fmt: skip


REPUB = ("2026-12-0015 → 2026-12-0115", "2026-12-0228 → 2026-12-0250")
REPUBLICATIONS = Probleme("republications", "revue", "Republiées", "Détail.", REPUB)


def test_issue_ouverte_avec_la_liste_des_cas(monkeypatch):
    ecrits = faux_github(monkeypatch, [], {})
    sante.synchroniser_issues([REPUBLICATIONS], MAINTENANT)
    [(methode, chemin, corps)] = ecrits
    assert (methode, chemin) == ("POST", "/issues")
    assert all(f"- {e}" in corps["body"] for e in REPUB) and MARQUEUR_ELEMENTS in corps["body"]


def test_issue_ancienne_recoit_la_liste_complete(monkeypatch):
    # Cas réel : issue #13, ouverte le 16/12/2026 sans liste ; une 25e republication arrive le 23/12
    ecrits = faux_github(monkeypatch, [issue(13, "republications", corps="24 fiche(s)…")], {})
    sante.synchroniser_issues([REPUBLICATIONS], MAINTENANT)
    [(methode, chemin, corps)] = ecrits
    assert (methode, chemin) == ("POST", "/issues/13/comments")
    assert corps["body"].startswith("Liste complète au 16/12/2026 (2 cas)")


def test_issue_completee_avec_les_seuls_cas_nouveaux(monkeypatch):
    deja = {13: [{"body": f"- {REPUB[0]}\n\n{MARQUEUR_ELEMENTS}"}]}
    ecrits = faux_github(monkeypatch, [issue(13, "republications")], deja)
    sante.synchroniser_issues([REPUBLICATIONS], MAINTENANT)
    [(_, _, corps)] = ecrits
    assert corps["body"].startswith("1 cas nouveau(x) depuis le dernier message (2 en tout)")
    assert REPUB[1] in corps["body"] and REPUB[0] not in corps["body"]


def test_rien_de_nouveau_rien_ecrit(monkeypatch):
    deja = {13: [{"body": f"- {REPUB[0]}\n- {REPUB[1]}\n\n{MARQUEUR_ELEMENTS}"}]}
    ecrits = faux_github(monkeypatch, [issue(13, "republications")], deja)
    sante.synchroniser_issues([REPUBLICATIONS], MAINTENANT)
    assert ecrits == []


def test_revue_fermee_par_l_equipe_pas_completee(monkeypatch):
    ecrits = faux_github(monkeypatch, [issue(13, "republications", etat="closed")], {})
    sante.synchroniser_issues([REPUBLICATIONS], MAINTENANT)
    assert ecrits == []
