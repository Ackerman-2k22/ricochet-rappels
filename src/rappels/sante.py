"""
Santé de la chaîne : indicateurs, alertes et issues GitHub (workflow sante.yml).

Deux sortes de problèmes :
- **alerte** : quelque chose est cassé et peut encore être réparé (collecte arrêtée, instantané de la semaine
  absent, fiche non collectée…). Le workflow échoue, donc GitHub prévient par mail, et une issue est ouverte ;
  elle est refermée automatiquement quand le problème disparaît.
- **revue** : un fait à regarder par un humain (fiche retirée de RappelConso, semaine d'instantané perdue).
  Une issue est ouverte une seule fois ; c'est à l'équipe de la fermer.

Chaque exécution ajoute une ligne à data/sante/indicateurs.jsonl : l'historique des indicateurs.
Bibliothèque standard uniquement (comme la collecte) : le workflow n'installe rien.
"""

import argparse
import gzip
import json
import os
import statistics
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from rappels.collect import off_releases, rappelconso
from rappels.estampille import cles_usine
from rappels.listes import evenements

# Seuils (choisis le 16/12/2026 d'après la cadence observée : une collecte toutes les 4 à 20 h)
COLLECTE_MAX_H = 36  # au-delà, la collecte est considérée comme arrêtée
FICHE_MAX_H = 36  # une fiche publiée depuis plus longtemps doit être dans le dépôt
JOUR_ALERTE_INSTANTANE = 2  # mercredi (lundi = 0) : instantané de la semaine attendu
WORKFLOWS_PLANIFIES = {"collect_rappels.yml", "snapshot_off.yml", "sante.yml"}
MARQUEUR = "<!-- sante:{} -->"


@dataclass
class Probleme:
    cle: str  # stable d'une exécution à l'autre : sert à retrouver l'issue
    gravite: str  # "alerte" ou "revue"
    titre: str
    detail: str


# ---------------------------------------------------------------- données


def lire_bronze(dossier):
    """{(numero_fiche, numero_version): fiche}, en gardant la première collecte de chaque version."""
    fiches = {}
    for f in sorted(dossier.glob("date=*/*.jsonl.gz")):
        with gzip.open(f, "rt", encoding="utf-8") as g:
            for ligne in g:
                r = json.loads(ligne)
                cle = rappelconso.cle(r)
                if cle not in fiches or r["_collecte_utc"] < fiches[cle]["_collecte_utc"]:
                    fiches[cle] = r
    return fiches


def heures(depuis, maintenant):
    return (maintenant - datetime.fromisoformat(depuis)).total_seconds() / 3600


def republication(retiree, api):
    """Fiche de l'API qui republie une fiche retirée : même marque, même libellé, publiée au plus tôt le
    même jour et dans les 30 jours. RappelConso supprime parfois une fiche et la recrée sous un nouveau
    numéro (24 cas sur 27 fiches retirées au 16/12/2026) ; sinon None."""

    def norm(t):
        return (t or "").strip().lower()

    debut = retiree["date_publication"][:10]
    fin = (date.fromisoformat(debut) + timedelta(days=30)).isoformat()
    candidates = [
        f
        for f in api
        if norm(f.get("marque_produit")) == norm(retiree.get("marque_produit"))
        and norm(f.get("libelle")) == norm(retiree.get("libelle"))
        and debut <= f["date_publication"][:10] <= fin
    ]
    return min(candidates, key=lambda f: f["date_publication"]) if candidates else None


def semaine(jour):
    a, s, _ = jour.isocalendar()
    return f"{a}-W{s:02d}"


def semaines_sans_instantane(dates, aujourd_hui):
    """Semaines ISO sans instantané, du premier instantané à la semaine en cours : (passées, en cours ?)."""
    if not dates:
        return [], True
    couvertes = {semaine(d) for d in dates}
    lundi = min(dates) - timedelta(days=min(dates).weekday())
    passees = []
    while lundi + timedelta(days=7) <= aujourd_hui:
        if semaine(lundi) not in couvertes:
            passees.append(semaine(lundi))
        lundi += timedelta(days=7)
    return passees, semaine(aujourd_hui) not in couvertes


# ---------------------------------------------------------------- GitHub


def api_github(chemin, methode="GET", corps=None):
    depot = os.environ.get("GITHUB_REPOSITORY", off_releases.DEPOT)
    requete = urllib.request.Request(
        f"https://api.github.com/repos/{depot}{chemin}",
        method=methode,
        data=json.dumps(corps).encode() if corps is not None else None,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ricochet-rappels/0.1"},
    )
    if jeton := os.environ.get("GITHUB_TOKEN"):
        requete.add_header("Authorization", f"Bearer {jeton}")
    with urllib.request.urlopen(requete, timeout=60) as reponse:
        return json.load(reponse)


def etat_github():
    workflows = api_github("/actions/workflows")["workflows"]
    inactifs = sorted(
        Path(w["path"]).name
        for w in workflows
        if Path(w["path"]).name in WORKFLOWS_PLANIFIES and w["state"] != "active"
    )
    runs = api_github("/actions/workflows/collect_rappels.yml/runs?status=success&per_page=1")
    derniere = runs["workflow_runs"][0]["created_at"] if runs["workflow_runs"] else None
    ci = api_github("/actions/workflows/ci.yml/runs?branch=main&status=completed&per_page=1")
    ci_main = ci["workflow_runs"][0]["conclusion"] if ci["workflow_runs"] else None
    return {"workflows_inactifs": inactifs, "derniere_collecte_utc": derniere, "ci_main": ci_main}


# ---------------------------------------------------------------- indicateurs


def indicateurs(bronze, api, listes, instantanes, github, maintenant):
    """Tous les chiffres de l'exécution. bronze : lire_bronze ; api : fiches de l'API RappelConso ;
    listes : fiches sans liste ; instantanes : dates d'export des Releases ; github : etat_github."""
    fiches_bronze = {n for n, _ in bronze}
    fiches_api = {f["numero_fiche"] for f in api}
    # Une fiche modifiée garde sa date de publication : seule une fiche absente du dépôt est en retard
    manquantes = sorted(
        f["numero_fiche"]
        for f in api
        if f["numero_fiche"] not in fiches_bronze
        and heures(f["date_publication"], maintenant) > FICHE_MAX_H
    )
    versions_en_attente = sum(
        1 for f in api if f["numero_fiche"] in fiches_bronze and rappelconso.cle(f) not in bronze
    )
    derniere = {}
    for (n, v), r in bronze.items():
        if n not in derniere or (v or 0) > (derniere[n].get("numero_version") or 0):
            derniere[n] = r
    retirees, republiees = [], []
    for n in sorted(fiches_bronze - fiches_api):
        if derniere[n].get("categorie_produit") != "alimentation":
            continue  # hors périmètre
        nouvelle = republication(derniere[n], api)
        if nouvelle:
            republiees.append(f"{n} → {nouvelle['numero_fiche']}")
        else:
            retirees.append(n)

    alim = [r for r in bronze.values() if r.get("categorie_produit") == "alimentation"]
    semaine_passee = [r for r in alim if heures(r["date_publication"], maintenant) <= 7 * 24]
    delais = [
        heures(r["date_publication"], datetime.fromisoformat(r["_collecte_utc"]))
        for r in semaine_passee
    ]
    mois = [r for r in alim if heures(r["date_publication"], maintenant) <= 30 * 24]
    remplies = [r for r in mois if (r.get("marque_salubrite") or "").strip()]
    lues = [r for r in remplies if cles_usine(r["marque_salubrite"], sans_fr=True)]

    passees, en_cours = semaines_sans_instantane(instantanes, maintenant.date())
    derniere = github.get("derniere_collecte_utc")
    return {
        "date_utc": maintenant.isoformat(timespec="seconds"),
        "heures_depuis_derniere_collecte": round(heures(derniere, maintenant), 1)
        if derniere
        else None,
        "fiches_api": len(fiches_api),
        "fiches_manquantes": manquantes,
        "versions_modifiees_en_attente": versions_en_attente,
        "fiches_retirees": retirees,
        "fiches_republiees": republiees,
        "fiches_sans_liste": listes,
        "fiches_alimentaires_7j": len(semaine_passee),
        "delai_collecte_median_h_7j": round(statistics.median(delais), 1) if delais else None,
        "part_estampilles_lues_30j": round(len(lues) / len(remplies), 3) if remplies else None,
        "dernier_instantane": max(instantanes).isoformat() if instantanes else None,
        "semaines_perdues": passees,
        "semaine_en_cours_sans_instantane": en_cours,
        "workflows_inactifs": github.get("workflows_inactifs", []),
        "ci_main": github.get("ci_main"),
    }


def bilan(ind, aujourd_hui):
    """Liste des problèmes à signaler, d'après les indicateurs."""
    p = []
    h = ind["heures_depuis_derniere_collecte"]
    if h is None or h > COLLECTE_MAX_H:
        p.append(Probleme("collecte-arretee", "alerte", "Collecte RappelConso arrêtée",
                          f"Dernière collecte réussie il y a {h} h (seuil : {COLLECTE_MAX_H} h). "
                          "Lancer `collect_rappels.yml` à la main et vérifier qu'il est actif."))  # fmt: skip
    if ind["fiches_manquantes"]:
        n = ind["fiches_manquantes"]
        p.append(Probleme("fiches-manquantes", "alerte", f"{len(n)} fiche(s) RappelConso non collectée(s)",
                          f"Publiées depuis plus de {FICHE_MAX_H} h, absentes du dépôt : {', '.join(n[:20])}"))  # fmt: skip
    if ind["fiches_sans_liste"]:
        n = ind["fiches_sans_liste"]
        p.append(Probleme("listes-manquantes", "alerte", f"{len(n)} fiche(s) sans liste « à surveiller »",
                          f"Juge vivant : fiches alimentaires sans liste publiée : {', '.join(n[:20])}"))  # fmt: skip
    if ind["semaine_en_cours_sans_instantane"] and aujourd_hui.weekday() >= JOUR_ALERTE_INSTANTANE:
        s = semaine(aujourd_hui)
        p.append(Probleme(f"instantane-{s}", "alerte", f"Instantané Open Food Facts manquant ({s})",
                          "Aucune Release `off-*` pour la semaine en cours. Lancer `snapshot_off.yml` à la "
                          "main avant dimanche : après, la semaine est perdue."))  # fmt: skip
    for w in ind["workflows_inactifs"]:
        p.append(Probleme(f"workflow-inactif-{w}", "alerte", f"Workflow désactivé : {w}",
                          "Le réactiver dans l'onglet Actions (désactivation après 60 jours sans activité ?)."))  # fmt: skip
    if ind["ci_main"] not in (None, "success"):
        p.append(Probleme("ci-main", "alerte", "Tests en échec sur main",
                          f"Dernière exécution de `ci.yml` sur `main` : {ind['ci_main']}."))  # fmt: skip
    for s in ind["semaines_perdues"]:
        p.append(Probleme(f"semaine-perdue-{s}", "revue", f"Semaine sans instantané OFF : {s}",
                          "Semaine terminée sans instantané : elle manquera au backtest. À noter dans "
                          "`docs/protocole.md` (écarts) si elle tombe dans une période évaluée."))  # fmt: skip
    if ind["fiches_republiees"]:
        n = len(ind["fiches_republiees"])
        p.append(Probleme("republications", "revue", "Fiches RappelConso republiées sous un nouveau numéro",
                          f"{n} fiche(s) alimentaire(s) ont été retirées puis republiées sous un autre numéro "
                          "(liste : `data/sante/republications.csv`). Risque pour le modèle et le juge vivant : "
                          "une republication tardive ressemble à un nouveau rappel. À trancher dans "
                          "`docs/protocole.md` : dater ces rappels par leur première publication ?"))  # fmt: skip
    for n in ind["fiches_retirees"]:
        p.append(Probleme(f"fiche-retiree-{n}", "revue", f"Fiche retirée de RappelConso : {n}",
                          "Présente dans `data/bronze/rappels/`, absente de l'API. Vérifier sur "
                          "rappel.conso.gouv.fr et décider de son traitement (CLAUDE.md §12)."))  # fmt: skip
    return p


# ---------------------------------------------------------------- issues


def synchroniser_issues(problemes, maintenant):
    """Ouvre une issue par problème nouveau ; ferme celles des alertes résolues. Les revues ne sont
    ouvertes qu'une fois, même si l'équipe a fermé l'issue."""
    issues = []
    for etat in ("open", "closed"):
        page = 1
        while lot := api_github(f"/issues?state={etat}&per_page=100&page={page}"):
            issues += [i for i in lot if "pull_request" not in i]
            page += 1
    par_cle = {}
    for i in issues:
        for ligne in (i.get("body") or "").splitlines():
            if ligne.startswith("<!-- sante:"):
                par_cle.setdefault(ligne[11:-4], []).append(i)
    actuels = {p.cle for p in problemes}
    for p in problemes:
        existantes = par_cle.get(p.cle, [])
        ouvertes = [i for i in existantes if i["state"] == "open"]
        if ouvertes or (p.gravite == "revue" and existantes):
            continue
        corps = f"{p.detail}\n\nOuverte automatiquement par `sante.yml` le {maintenant:%d/%m/%Y à %H:%M} UTC.\n\n{MARQUEUR.format(p.cle)}"
        api_github("/issues", "POST", {"title": f"[santé] {p.titre}", "body": corps})
        print(f"issue ouverte : {p.titre}")
    for cle, liste in par_cle.items():
        for i in liste:
            if (
                i["state"] == "open"
                and cle not in actuels
                and not cle.startswith(("semaine-perdue-", "fiche-retiree-"))
            ):
                api_github(f"/issues/{i['number']}/comments", "POST",
                           {"body": f"Résolu le {maintenant:%d/%m/%Y à %H:%M} UTC (contrôle `sante.yml`)."})  # fmt: skip
                api_github(f"/issues/{i['number']}", "PATCH", {"state": "closed"})
                print(f"issue fermée : {i['title']}")


# ---------------------------------------------------------------- sortie


def resume(ind, problemes):
    lignes = ["## Santé de la chaîne", "", "| Indicateur | Valeur |", "|---|---|"]
    for k, v in ind.items():
        if isinstance(v, list):
            v = f"{len(v)}" + (f" ({', '.join(v[:5])}{'…' if len(v) > 5 else ''})" if v else "")
        lignes.append(f"| {k} | {v} |")
    lignes += ["", f"**{sum(p.gravite == 'alerte' for p in problemes)} alerte(s), "
               f"{sum(p.gravite == 'revue' for p in problemes)} point(s) à revoir.**", ""]  # fmt: skip
    lignes += [f"- {'🔴' if p.gravite == 'alerte' else '🟡'} {p.titre}" for p in problemes]
    return "\n".join(lignes) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bronze", default="data/bronze/rappels")
    ap.add_argument("--listes", default="data/listes/reference")
    ap.add_argument("--historique", default="data/sante/indicateurs.jsonl")
    ap.add_argument("--resume", help="fichier où écrire le résumé Markdown")
    ap.add_argument("--issues", action="store_true", help="ouvrir et fermer les issues GitHub")
    a = ap.parse_args()

    maintenant = datetime.now(UTC)
    bronze = lire_bronze(Path(a.bronze))
    api = rappelconso.telecharger()
    sans_liste = [r["numero_fiche"] for r, _ in evenements(Path(a.bronze), Path(a.listes))]
    instantanes = [date.fromisoformat(n[4:14]) for n, _, _ in off_releases.instantanes()]
    ind = indicateurs(bronze, api, sans_liste, instantanes, etat_github(), maintenant)
    problemes = bilan(ind, maintenant.date())

    historique = Path(a.historique)
    historique.parent.mkdir(parents=True, exist_ok=True)
    with (historique.parent / "republications.csv").open("w", encoding="utf-8", newline="\n") as f:
        f.write("fiche_retiree,fiche_republiee\n")
        f.writelines(ligne.replace(" → ", ",") + "\n" for ligne in ind["fiches_republiees"])
    with historique.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ind, ensure_ascii=False) + "\n")
    texte = resume(ind, problemes)
    print(texte)
    if a.resume:
        with open(a.resume, "a", encoding="utf-8") as f:
            f.write(texte)
    if a.issues:
        synchroniser_issues(problemes, maintenant)
    alertes = sum(p.gravite == "alerte" for p in problemes)
    if sortie := os.environ.get("GITHUB_OUTPUT"):
        with open(sortie, "a", encoding="utf-8") as f:
            f.write(f"alertes={alertes}\n")


if __name__ == "__main__":
    main()
