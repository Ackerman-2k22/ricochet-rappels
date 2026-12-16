# Banc d'essai Spark contre DuckDB

Mesuré le 16/12/2026. Règle fixée à l'avance (CLAUDE.md §5) : **on garde Spark seulement s'il gagne, ou s'il est
exigé par la grille d'évaluation de l'école.** L'école n'impose aucune grille ni aucun outil (précisé le
16/12/2026) : le choix se fait uniquement sur nos besoins et nos ressources.

## Résultat en bref

Sur la tâche que CLAUDE.md réservait à Spark (normaliser l'historique Open Food Facts), les deux moteurs produisent
**exactement les mêmes données**, et **DuckDB est plus rapide et plus sobre dans tous les cas mesurés** :

- **runner Linux de GitHub Actions** (4 vCPU, 16 Go), 4 instantanés, tâche complète :
  - **2,9 s contre 16,6 s**, démarrage compris (5,8 fois plus rapide) ;
  - **316 Mo contre 3,7 Go** de mémoire au pic (12 fois moins) ;
- **portable Windows de l'équipe** : la tâche complète **échoue 3 fois sur 3 avec Spark** ; DuckDB la réussit.

Selon la règle, **Spark est écarté** pour ce traitement. L'école n'imposant pas d'outil, la décision est définitive.

## La tâche, identique dans les deux moteurs

C'est la normalisation de l'historique Open Food Facts, l'équivalent de `silver_off_produits` :

1. lire N instantanés Parquet hebdomadaires (`data/bronze/off/off_*.parquet`) ;
2. garder les produits qui ont un `emb_codes` ou un `emb_codes_tags` ;
3. calculer les usines et les marques avec les fonctions Python du projet (`rappels.estampille`, `rappels.marques`) :
   l'implémentation unique exigée par CLAUDE.md §11, donc des UDF Python dans les deux moteurs ;
4. garder les produits rattachés à au moins une usine et dédoublonner par (instantané, code) ;
5. écrire le résultat en Parquet.

Une variante **« cœur »** fait les étapes 1, 2, 4 et 5 sans fonction Python, pour mesurer le moteur seul.

**Données** : les 4 instantanés du 23/11 au 15/12/2026, soit 552 Mo de Parquet et 19 790 300 lignes lues.
Résultat : 892 469 lignes pour la variante cœur, 272 557 pour la tâche complète.

## Méthode

- Chaque mesure tourne dans **un processus séparé**, 3 fois ; le tableau donne la **médiane**.
- **Tâche** : temps du calcul seul. **Processus complet** : temps vu de l'extérieur, démarrage du moteur compris
  (la JVM pour Spark).
- **Pic mémoire** : somme des RSS de l'arbre de processus (JVM et workers Python de Spark compris), relevée toutes
  les 50 ms avec psutil.
- **Contrôle** : nombre de lignes et somme de contrôle du résultat, calculés de la même façon pour les deux moteurs.
  Ils sont identiques dans tous les cas où les deux moteurs ont terminé.
- **Réglages** : DuckDB 2.0.1 avec autant de threads que de cœurs et les mêmes UDF que le plugin dbt ;
  Spark 4.3.0 en `local[*]`, 4 Go pour le driver, autant de partitions de shuffle que de cœurs (200 par défaut),
  UDF vectorisées (`pandas_udf`, Arrow), la forme recommandée.
- Script : [`scripts/benchmark_spark_duckdb.py`](../scripts/benchmark_spark_duckdb.py). Résultats bruts :
  [`docs/benchmark/`](benchmark/).

## Résultats sur le runner Linux de GitHub Actions (référence)

Intel Xeon 6973P-C, 4 threads, 16,8 Go, Python 3.12. Exécution
[49759875840](https://github.com/Ackerman-2k22/ricochet-rappels/actions/runs/49759875840).

| Instantanés | Variante | Moteur | Tâche (s) | Processus complet (s) | Pic mémoire (Mo) | Lignes | Échecs |
|---|---|---|---|---|---|---|---|
| 1 | cœur | DuckDB | 0,3 | 0,3 | 240 | 223 834 | 0/3 |
| 1 | cœur | Spark | 5,5 | 10,3 | 1 402 | 223 834 | 0/3 |
| 1 | complète | DuckDB | 0,8 | 0,9 | 265 | 68 217 | 0/3 |
| 1 | complète | Spark | 8,2 | 13,6 | 3 197 | 68 217 | 0/3 |
| 4 | cœur | DuckDB | 0,7 | 0,8 | 326 | 892 469 | 0/3 |
| 4 | cœur | Spark | 7,4 | 11,7 | 1 894 | 892 469 | 0/3 |
| 4 | complète | DuckDB | 2,8 | 2,9 | 316 | 272 557 | 0/3 |
| 4 | complète | Spark | 11,2 | 16,6 | 3 746 | 272 557 | 0/3 |

Une seconde exécution le même jour ([49764144325](https://github.com/Ackerman-2k22/ricochet-rappels/actions/runs/49764144325))
donne des temps plus longs, les runners partagés variant d'une exécution à l'autre, mais des écarts du même ordre :
4,7 s contre 22,3 s (4 instantanés, tâche complète, démarrage compris) et 308 Mo contre 3,7 Go.

Écarts (Spark ÷ DuckDB), première exécution :

| Instantanés | Variante | Tâche | Processus complet | Pic mémoire |
|---|---|---|---|---|
| 1 | cœur | × 18,5 | × 30,0 | × 5,8 |
| 1 | complète | × 9,9 | × 15,3 | × 12,0 |
| 4 | cœur | × 9,9 | × 14,9 | × 5,8 |
| 4 | complète | × 4,0 | × 5,8 | × 11,8 |

## Résultats sur un portable de l'équipe (Windows)

Intel Core i7-13620H, 16 threads, 16,9 Go, Windows 11, Python 3.13.

| Instantanés | Variante | Moteur | Tâche (s) | Processus complet (s) | Pic mémoire (Mo) | Lignes | Échecs |
|---|---|---|---|---|---|---|---|
| 1 | cœur | DuckDB | 1,1 | 1,4 | 253 | 223 834 | 0/3 |
| 1 | cœur | Spark | 27,5 | 54,5 | 1 358 | 223 834 | 0/3 |
| 1 | complète | DuckDB | 4,4 | 4,8 | 331 | 68 217 | 0/3 |
| 1 | complète | Spark | — | — | — | — | **3/3** |
| 4 | cœur | DuckDB | 2,6 | 2,9 | 537 | 892 469 | 0/3 |
| 4 | cœur | Spark | 35,1 | 61,1 | 1 720 | 892 469 | 0/3 |
| 4 | complète | DuckDB | 12,9 | 13,2 | 564 | 272 557 | 0/3 |
| 4 | complète | Spark | — | — | — | — | **3/3** |

- **Spark échoue sur la tâche complète.** Les workers Python s'arrêtent net (« Python worker exited unexpectedly »)
  dès qu'une UDF Python est suivie d'un dédoublonnage et d'une écriture du résultat. Chaque élément seul fonctionne,
  y compris les UDF sur les vraies données et avec 16 workers. Testé sans succès : UDF ligne à ligne au lieu de
  `pandas_udf`, 4 workers au lieu de 16, `spark.python.worker.reuse=false`, matérialisation avant le dédoublonnage.
  Mesures faites avec PySpark 4.3.0 ; avec la version 4.0.0 installée sur le poste, les workers plantaient déjà
  sur un test minimal.
- **Piège rencontré** : une configuration Hadoop installée sur le poste (`HADOOP_HOME`) fait de HDFS
  (`localhost:9000`) le système de fichiers par défaut. Le script force `spark.hadoop.fs.defaultFS=file:///`.
- **Mesures bruitées** : des essais isolés le même matin donnaient jusqu'à 2 à 3 fois moins pour les deux moteurs
  (1,9 s au lieu de 4,4 s pour DuckDB, tâche complète, 1 instantané ; 10,0 s au lieu de 27,5 s pour Spark,
  variante cœur, 1 instantané). L'état du portable (alimentation,
  autres programmes) compte. Le sens et l'ordre de grandeur ne changent pas ; la référence reste le runner Linux.

## Lecture

- **Le démarrage pèse lourd pour Spark** : environ 5,4 s de JVM et de session hors calcul, contre 0,1 s pour DuckDB.
- **Le calcul aussi** : même sans fonction Python (variante cœur), Spark met 7,4 s là où DuckDB met 0,7 s.
- **Le parsing Python domine le coût de DuckDB** : 0,7 s pour la variante cœur, 2,8 s pour la tâche complète
  (4 instantanés). C'est là qu'il faudra optimiser si l'historique grossit beaucoup.
- **Coût d'un instantané de plus** (tâche complète, Linux) : 0,66 s pour DuckDB, 1,00 s pour Spark. Par
  extrapolation linéaire, **non mesurée**, l'écart ne se resserre pas avec les instantanés à venir (environ 16 en mars).
- **Mémoire** : 3,7 Go au pic pour Spark contre 0,3 Go pour DuckDB. Sur un portable de 8 Go (mode « léger » de
  CLAUDE.md §5), Spark occuperait près de la moitié de la mémoire.

## Conclusion et suite

- **Spark est écarté** de la normalisation de l'historique OFF : il ne gagne ni en temps, ni en mémoire, ni en
  robustesse sur nos portables. DuckDB (et dbt-duckdb pour la couche silver) reste le moteur unique.
- **Aucune exigence extérieure ne le fait revenir** : l'école n'impose pas d'outil. Si le projet devait un jour
  dépasser une machine, il faudrait refaire le banc d'essai à ce volume ; sous Linux, jamais sur les portables Windows.
- Le script et le workflow restent dans le dépôt : le banc d'essai peut être relancé à tout moment, par exemple
  quand l'historique aura grossi.

## Limites

- Un seul type de runner Linux (4 vCPU) ; Spark peut mieux s'en sortir sur une machine ou un cluster plus gros,
  mais ce n'est pas notre contrainte (0 €, pas de serveur).
- Réglages Spark modestes et usuels en local ; pas de réglage fin (mémoire des exécuteurs, taille des lots Arrow).
- PySpark signale ne pas prendre complètement en charge pandas 3 (installé sur les deux machines).
- Volume modeste : 4 instantanés, 552 Mo. C'est le volume réel du projet au 16/12/2026.

## Reproduire

```bash
pip install -e ".[benchmark]"                       # pyspark, psutil ; Java 17 requis pour Spark
python -m rappels.collect.off_releases --derniers 4
python scripts/benchmark_spark_duckdb.py campagne --repetitions 3 --sortie resultats.json
python scripts/benchmark_spark_duckdb.py tableau resultats.json
```

Ou sur GitHub : Actions → « Banc d'essai Spark / DuckDB » → Run workflow.
