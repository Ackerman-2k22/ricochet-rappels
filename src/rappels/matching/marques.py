"""
Regroupement des marques mal orthographiées avec Splink (CLAUDE.md §4).

Entrée : couche silver (data/rappels.duckdb, après `dbt build`). Une fiche par clé de marque rattachée à
au moins une usine, côté Open Food Facts et côté RappelConso. Sortie : data/referentiels/marques_groupes.csv,
qui ne contient que les clés regroupées avec au moins une autre ; rappels.marques.meme_marque l'utilise.

Splink ne remplace pas l'estampille : il dit seulement si deux noms désignent la même marque.
"""

import argparse
import csv
from pathlib import Path

import duckdb
import pandas as pd
import splink.comparison_level_library as cll
import splink.comparison_library as cl
from splink import DuckDBAPI, Linker, SettingsCreator, block_on

from rappels.marques import mots_marques

# Probabilité d'appariement minimale pour regrouper deux marques. Choisie le 07/12/2026 sur échantillon :
# au-dessus de 0,8, presque uniquement la même marque ; entre 0,7 et 0,8, des erreurs nettes
# (« madameflavour » / « madameloik », « laiteriecollet » / « laiteriedesavoie »).
SEUIL = 0.8
# Graine fixe pour l'échantillonnage des u : deux lancements sur les mêmes données donnent les mêmes groupes
# (voir aussi le choix de la forme représentative dans fiches_marques).
GRAINE = 2026


def fiches_marques(base):
    """Une ligne par clé de marque : mots, clé sans mots vides, usines où elle apparaît."""
    con = duckdb.connect(str(base), read_only=True)
    lignes = con.execute("""
        select p.brands as texte, u.usine
        from silver_off_produits p, unnest(p.usines) as u(usine)
        union all
        select r.marque_produit, u.usine
        from silver_rappels r join silver_rappels_usines u using (numero_fiche, numero_version)
    """).fetchall()
    marques = {}
    for texte, usine in lignes:
        for cle, mots in mots_marques(texte).items():
            m = marques.setdefault(cle, {"cle": cle, "mots": mots, "usines": set()})
            m["usines"].add(usine)
            # Une même clé s'écrit de plusieurs façons (« L'état du… », « Letat du… ») et DuckDB ne rend pas
            # les lignes dans un ordre fixe : on garde la forme la plus découpée, puis la première par ordre
            # alphabétique, pour que deux lancements donnent les mêmes groupes.
            if (-len(mots), mots) < (-len(m["mots"]), m["mots"]):
                m["mots"] = mots
    df = pd.DataFrame(marques.values()).sort_values("cle", ignore_index=True)
    df["usines"] = df["usines"].map(sorted)
    df["cle_courte"] = df["mots"].map("".join)
    df["debut"] = df["cle_courte"].str[:4]
    df["fin"] = df["cle_courte"].str[-4:]
    return df


def regrouper(df, seuil=SEUIL):
    reglages = SettingsCreator(
        link_type="dedupe_only",
        unique_id_column_name="cle",
        blocking_rules_to_generate_predictions=[
            block_on("usines", arrays_to_explode=["usines"]),
            block_on("debut"),
            block_on("fin"),
        ],
        comparisons=[
            cl.CustomComparison(
                [
                    cll.NullLevel("cle_courte"),
                    cll.ExactMatchLevel("cle_courte"),
                    # 2 fautes : indice fort seulement sur un nom long (« cora » / « coop »)
                    cll.CustomLevel(
                        "damerau_levenshtein(cle_courte_l, cle_courte_r) <= 2 "
                        "and least(length(cle_courte_l), length(cle_courte_r)) >= 10",
                        label_for_charts="2 fautes au plus, 10 lettres et plus",
                    ),
                    cll.DamerauLevenshteinLevel("cle_courte", 1),
                    cll.JaroWinklerLevel("cle_courte", 0.92),
                    cll.JaroWinklerLevel("cle_courte", 0.85),
                    cll.ElseLevel(),
                ],
                output_column_name="cle_courte",
            ),
            cl.ArrayIntersectAtSizes("mots", [2, 1]),
            cl.ArrayIntersectAtSizes("usines", [2, 1]),
        ],
    )
    db = DuckDBAPI()
    linker = Linker(db.register(df, table_name="marques"), reglages)
    linker.training.estimate_probability_two_random_records_match(
        [block_on("cle_courte")], recall=0.6
    )
    linker.training.estimate_u_using_random_sampling(max_pairs=2e6, seed=GRAINE)
    linker.training.estimate_parameters_using_expectation_maximisation(block_on("debut"))
    linker.training.estimate_parameters_using_expectation_maximisation(block_on("fin"))
    paires = linker.inference.predict(threshold_match_probability=0.5).as_pandas_dataframe()
    # Même clé sans articles (« coop » / « lacoop ») : toujours la même marque, quel que soit le score
    retenues = paires[
        (paires["match_probability"] >= seuil) | (paires["cle_courte_l"] == paires["cle_courte_r"])
    ]
    return paires, composantes(retenues[["cle_l", "cle_r"]].itertuples(index=False))


def composantes(aretes):
    """{clé : nom du groupe} : composantes connexes des paires retenues (union-find).
    Le nom du groupe est sa clé la plus courte, puis la première dans l'ordre alphabétique."""
    parent = {}

    def racine(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in aretes:
        parent[racine(a)] = racine(b)
    membres = {}
    for x in parent:
        membres.setdefault(racine(x), []).append(x)
    return {x: min(cles, key=lambda c: (len(c), c)) for cles in membres.values() for x in cles}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", default="data/rappels.duckdb")
    ap.add_argument("--sortie", default="data/referentiels/marques_groupes.csv")
    ap.add_argument("--paires", help="écrire aussi les paires évaluées (CSV), pour contrôle")
    ap.add_argument("--seuil", type=float, default=SEUIL)
    a = ap.parse_args()

    df = fiches_marques(Path(a.base))
    paires, groupe_de = regrouper(df, a.seuil)
    groupes = pd.DataFrame(sorted(groupe_de.items()), columns=["cle", "groupe"])
    groupes = groupes.sort_values(["groupe", "cle"])

    sortie = Path(a.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    groupes.to_csv(sortie, index=False, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    if a.paires:
        paires.sort_values("match_probability", ascending=False).to_csv(a.paires, index=False)
    print(
        f"{len(df)} marques, {len(paires)} paires au-dessus de 0,5, "
        f"{groupes['groupe'].nunique()} groupes ({len(groupes)} clés) au seuil {a.seuil}"
    )


if __name__ == "__main__":
    main()
