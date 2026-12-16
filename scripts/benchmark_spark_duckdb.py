"""
Banc d'essai Spark contre DuckDB (CLAUDE.md §5) : même tâche, mêmes fichiers, même machine.

Tâche : normaliser l'historique Open Food Facts, comme silver_off_produits.
  1. lire N instantanés Parquet (data/bronze/off/off_*.parquet) ;
  2. garder les produits qui ont un emb_codes ou un emb_codes_tags ;
  3. calculer usines et marques avec les fonctions du projet (rappels.estampille, rappels.marques) ;
  4. garder les produits avec au moins une usine, dédoublonner par (instantané, code) ;
  5. écrire le résultat en Parquet.
Variante « coeur » : étapes 1, 2, 4 (sans usine) et 5, sans fonction Python, pour isoler le moteur.

Chaque mesure tourne dans un processus séparé. La mémoire est le pic de RSS de l'arbre de processus
(JVM et workers Python de Spark compris), relevé toutes les 50 ms avec psutil.

Usage :
  python scripts/benchmark_spark_duckdb.py campagne --repetitions 3 --sortie resultats.json
  python scripts/benchmark_spark_duckdb.py tableau resultats.json      # tableau Markdown
Dépendances : pip install -e ".[benchmark]" ; Java 17 pour Spark. Le workflow benchmark.yml le lance
sur le runner Linux standard de GitHub Actions.
"""

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
FICHIERS = sorted((RACINE / "data" / "bronze" / "off").glob("off_*.parquet"))
RE_DATE = r"off_(\d{4}-\d{2}-\d{2})\.parquet"


# ---------------------------------------------------------------- DuckDB


def duckdb_tache(fichiers, sortie, variante, threads):
    import duckdb

    from rappels.estampille import cles_usine
    from rappels.marques import norm_marque

    con = duckdb.connect()
    con.execute(f"SET threads = {threads}")
    if variante == "complet":
        # Comme le plugin dbt rappels.silver_udf
        con.create_function("cles_usine", lambda t: sorted(cles_usine(t)), ["VARCHAR"], "VARCHAR[]")
        con.create_function(
            "norm_marque", lambda t: sorted(norm_marque(t)), ["VARCHAR"], "VARCHAR[]"
        )
        calculs, filtre = (
            "cles_usine(emb) AS usines, norm_marque(brands) AS marques",
            "len(usines) > 0",
        )
    else:
        calculs, filtre = "NULL::VARCHAR[] AS usines, NULL::VARCHAR[] AS marques", "true"
    liste = ", ".join(f"'{f.as_posix()}'" for f in fichiers)
    con.execute(f"""
        COPY (
            WITH brut AS (
                SELECT CAST(regexp_extract(filename, '{RE_DATE}', 1) AS DATE) AS date_instantane,
                       coalesce(code, '') AS code, brands, last_modified_t,
                       coalesce(emb_codes, '') || ' ' || coalesce(emb_codes_tags, '') AS emb
                FROM read_parquet([{liste}], filename = true)
                WHERE coalesce(emb_codes, emb_codes_tags) IS NOT NULL
            ), lus AS (SELECT *, {calculs} FROM brut)
            SELECT date_instantane, code, usines, marques
            FROM lus
            WHERE {filtre}
            QUALIFY row_number() OVER (
                PARTITION BY date_instantane, code ORDER BY last_modified_t DESC NULLS LAST) = 1
        ) TO '{sortie.as_posix()}' (FORMAT parquet)
    """)


# ---------------------------------------------------------------- Spark


def spark_session(threads):
    from pyspark.sql import SparkSession

    return (
        SparkSession.builder.master(f"local[{threads}]")
        .appName("benchmark-rappels")
        .config("spark.ui.enabled", "false")
        # Une configuration Hadoop locale (HADOOP_HOME) peut faire de HDFS le système de fichiers
        # par défaut : on force le disque local
        .config("spark.hadoop.fs.defaultFS", "file:///")
        .config("spark.driver.memory", "4g")
        # Réglage local usuel : autant de partitions de shuffle que de cœurs (200 par défaut)
        .config("spark.sql.shuffle.partitions", str(threads))
        .getOrCreate()
    )


def spark_tache(spark, fichiers, sortie, variante):
    import pandas as pd
    from pyspark.sql import Window
    from pyspark.sql import functions as F
    from pyspark.sql import types as T

    from rappels.estampille import cles_usine
    from rappels.marques import norm_marque

    liste = T.ArrayType(T.StringType())

    if os.environ.get("BENCH_UDF", "pandas") == "pandas":  # vectorisée (Arrow), recommandée

        @F.pandas_udf(liste)
        def usines_udf(s: pd.Series) -> pd.Series:
            return s.map(lambda t: sorted(cles_usine(t)))

        @F.pandas_udf(liste)
        def marques_udf(s: pd.Series) -> pd.Series:
            return s.map(lambda t: sorted(norm_marque(t)))

    else:  # ligne à ligne
        usines_udf = F.udf(lambda t: sorted(cles_usine(t)), liste)
        marques_udf = F.udf(lambda t: sorted(norm_marque(t)), liste)

    df = (
        spark.read.parquet(*[f.as_posix() for f in fichiers])
        .where(F.coalesce("emb_codes", "emb_codes_tags").isNotNull())
        .select(
            F.regexp_extract(F.col("_metadata.file_path"), RE_DATE, 1)
            .cast("date")
            .alias("date_instantane"),
            F.coalesce("code", F.lit("")).alias("code"),
            "brands",
            "last_modified_t",
            F.concat_ws(
                " ", F.coalesce("emb_codes", F.lit("")), F.coalesce("emb_codes_tags", F.lit(""))
            ).alias("emb"),
        )
    )
    if variante == "complet":
        df = df.withColumn("usines", usines_udf("emb")).withColumn("marques", marques_udf("brands"))
        df = df.where(F.size("usines") > 0)
    else:
        df = df.withColumn("usines", F.lit(None).cast(liste)).withColumn(
            "marques", F.lit(None).cast(liste)
        )
    rang = Window.partitionBy("date_instantane", "code").orderBy(
        F.col("last_modified_t").desc_nulls_last()
    )
    (
        df.withColumn("rang", F.row_number().over(rang))
        .where("rang = 1")
        .select("date_instantane", "code", "usines", "marques")
        .write.mode("overwrite")
        .parquet(sortie.as_posix())
    )


# ---------------------------------------------------------------- une mesure (processus enfant)


def executer(a):
    debut = time.perf_counter()
    fichiers = FICHIERS[-a.instantanes :]
    sortie = Path(a.sortie)
    if a.moteur == "duckdb":
        t0 = time.perf_counter()
        duckdb_tache(fichiers, sortie, a.variante, a.threads)
        tache = time.perf_counter() - t0
    else:
        spark = spark_session(a.threads)
        t0 = time.perf_counter()
        spark_tache(spark, fichiers, sortie, a.variante)
        tache = time.perf_counter() - t0
        spark.stop()
    print(json.dumps({"tache_s": tache, "processus_s": time.perf_counter() - debut}))


# ---------------------------------------------------------------- campagne (processus parent)


def empreinte(sortie):
    """Nombre de lignes et somme de contrôle du résultat, calculées de la même façon pour les deux moteurs."""
    import duckdb

    chemin = sortie.as_posix() + ("/*.parquet" if sortie.is_dir() else "")
    return duckdb.execute(f"""
        SELECT count(*), sum(hash(cast(date_instantane AS VARCHAR) || '|' || code || '|'
                   || coalesce(array_to_string(usines, ','), '') || '|'
                   || coalesce(array_to_string(marques, ','), '')))::VARCHAR
        FROM read_parquet('{chemin}')
    """).fetchall()[0]


def mesurer(cmd, env):
    import psutil

    pic, fin = 0, threading.Event()
    debut = time.perf_counter()
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, text=True
    )
    p = psutil.Process(proc.pid)

    def surveiller():
        nonlocal pic
        while not fin.is_set():
            try:
                arbre = [p, *p.children(recursive=True)]
                pic = max(pic, sum(q.memory_info().rss for q in arbre if q.is_running()))
            except psutil.Error:
                pass
            time.sleep(0.05)

    t = threading.Thread(target=surveiller, daemon=True)
    t.start()
    sortie, _ = proc.communicate()
    mur = time.perf_counter() - debut
    fin.set()
    t.join()
    if proc.returncode != 0:
        return {"echec": proc.returncode, "mur_s": mur}
    # Sous Windows, l'arrêt de Spark écrit encore des messages système après la ligne de résultat
    resultat = next(lg for lg in reversed(sortie.splitlines()) if lg.startswith('{"tache_s"'))
    return {**json.loads(resultat), "mur_s": mur, "pic_rss_mo": pic / 1e6}


def campagne(a):
    import psutil

    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    env.pop("SPARK_HOME", None)  # utiliser le Spark du paquet pyspark, pas une installation locale
    env["PYSPARK_PYTHON"] = env["PYSPARK_DRIVER_PYTHON"] = sys.executable
    dossier = RACINE / "data" / "benchmark"
    dossier.mkdir(parents=True, exist_ok=True)
    resultats = []
    for n in a.tailles:
        for variante in ("coeur", "complet"):
            for moteur in ("duckdb", "spark"):
                sortie = (
                    dossier / f"{moteur}_{variante}_{n}{'.parquet' if moteur == 'duckdb' else ''}"
                )
                essais = []
                for i in range(a.repetitions):
                    cmd = [sys.executable, __file__, "executer", "--moteur", moteur, "--variante",
                           variante, "--instantanes", str(n), "--threads", str(a.threads),
                           "--sortie", str(sortie)]  # fmt: skip
                    m = mesurer(cmd, env)
                    essais.append(m)
                    print(
                        f"{moteur:6s} {variante:7s} {n} instantané(s) essai {i + 1} : {m}",
                        flush=True,
                    )
                ok = [e for e in essais if "echec" not in e]
                ligne = {"moteur": moteur, "variante": variante, "instantanes": n,
                         "echecs": len(essais) - len(ok), "essais": essais}  # fmt: skip
                if ok:
                    for k in ("tache_s", "processus_s", "mur_s", "pic_rss_mo"):
                        ligne[f"{k}_mediane"] = statistics.median(e[k] for e in ok)
                    ligne["lignes"], ligne["somme_controle"] = empreinte(sortie)
                resultats.append(ligne)
    machine = {
        "processeur": processeur(),
        "coeurs_logiques": psutil.cpu_count(),
        "ram_go": round(psutil.virtual_memory().total / 1e9, 1),
        "os": platform.platform(),
        "python": platform.python_version(),
        "threads": a.threads,
        "fichiers": [f.name for f in FICHIERS],
    }
    for paquet in ("duckdb", "pyspark"):
        machine[paquet] = __import__(paquet).__version__
    Path(a.sortie).write_text(
        json.dumps({"machine": machine, "resultats": resultats}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def processeur():
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for ligne in cpuinfo.read_text().splitlines():
            if ligne.startswith("model name"):
                return ligne.split(":", 1)[1].strip()
    return platform.processor()


def tableau(a):
    r = json.loads(Path(a.fichier).read_text(encoding="utf-8"))
    m = r["machine"]
    print(f"Machine : {m['processeur']}, {m['coeurs_logiques']} threads, {m['ram_go']} Go, {m['os']}, "
          f"Python {m['python']}, DuckDB {m['duckdb']}, PySpark {m['pyspark']}\n")  # fmt: skip
    print("| Instantanés | Variante | Moteur | Tâche (s) | Processus complet (s) | Pic mémoire (Mo) "
          "| Lignes | Échecs |")  # fmt: skip
    print("|---|---|---|---|---|---|---|---|")
    for x in r["resultats"]:
        if "tache_s_mediane" in x:
            mesures = (f"{x['tache_s_mediane']:.1f} | {x['mur_s_mediane']:.1f} | "
                       f"{x['pic_rss_mo_mediane']:.0f} | {x['lignes']}")  # fmt: skip
        else:
            mesures = "— | — | — | —"
        print(f"| {x['instantanes']} | {x['variante']} | {x['moteur']} | {mesures} | "
              f"{x['echecs']}/{len(x['essais'])} |")  # fmt: skip


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sous = ap.add_subparsers(dest="commande", required=True)
    e = sous.add_parser("executer")
    e.add_argument("--moteur", choices=["duckdb", "spark"], required=True)
    e.add_argument("--variante", choices=["coeur", "complet"], required=True)
    e.add_argument("--instantanes", type=int, required=True)
    e.add_argument("--threads", type=int, required=True)
    e.add_argument("--sortie", required=True)
    c = sous.add_parser("campagne")
    c.add_argument("--repetitions", type=int, default=3)
    c.add_argument("--tailles", type=int, nargs="+", default=[1, 4])
    c.add_argument("--threads", type=int, default=os.cpu_count())
    c.add_argument("--sortie", default="benchmark_spark_duckdb.json")
    t = sous.add_parser("tableau")
    t.add_argument("fichier")
    a = ap.parse_args()
    {"executer": executer, "campagne": campagne, "tableau": tableau}[a.commande](a)


if __name__ == "__main__":
    main()
