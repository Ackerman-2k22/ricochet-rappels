# Journal des décisions

Une entrée par décision, datée, la plus récente en haut. Une décision qui change est corrigée par une
nouvelle entrée, jamais effacée.

## 2026-12-16 — Spark écarté de la normalisation de l'historique OFF

- **Décision** : application de la règle fixée dans CLAUDE.md §5 (« on garde Spark seulement s'il gagne ou s'il
  est exigé par la grille »). Spark ne gagne pas, et l'école n'impose aucun outil (précisé le 16/12/2026) :
  DuckDB reste le moteur unique.
- **Mesures** (`docs/benchmark_spark_duckdb.md`) : même tâche, résultats identiques. Sur le runner Linux de GitHub
  Actions, 4 instantanés : DuckDB 2,9 s et 316 Mo, Spark 16,6 s et 3,7 Go. Sur un portable Windows de l'équipe,
  Spark échoue 3 fois sur 3 sur la tâche complète.
- **Principe** : sans grille imposée, chaque outil est choisi sur nos besoins et nos ressources (0 €, 3 portables,
  GitHub Actions), et un outil lourd doit prouver qu'il apporte quelque chose.

## 2026-12-07 — Groupes de marques Splink dans la comparaison des marques

- **Décision** : `meme_marque` considère comme une même marque deux noms regroupés par Splink
  (`data/referentiels/marques_groupes.csv`), en plus de l'égalité et de l'inclusion.
- **Raison** : des fautes de frappe créaient de fausses « autres marques ». Sur l'instantané du 30/11/2026,
  674 lignes « à surveiller » et 33 fiches reliées venaient uniquement de ces fautes.
- **Effet sur le juge vivant** : les listes de référence publiées avant la fusion de ce changement restent telles
  quelles ; celles publiées ensuite utilisent les groupes. L'évaluation de mars distingue les deux périodes
  par la date du commit de fusion.
- **Contrôle** : 40 groupes tirés au hasard, 39 corrects (contrôle manuel, à revoir par l'équipe).

## 2026-12-07 — Démarrage du juge vivant avec la référence « toute l'usine »

- **Décision** : publier dès maintenant, pour chaque nouvelle fiche alimentaire, la liste « à surveiller » de la
  référence 1 du protocole (tous les produits d'autres marques de la même usine), sans attendre le modèle.
- **Raison** : le juge vivant couvre décembre 2026 → mars 2027 ; chaque semaine sans liste publiée est perdue
  pour l'évaluation de mars.
- **Mise en œuvre** : `python -m rappels.listes`, appelé par `collect_rappels.yml` ; un CSV par fiche dans
  `data/listes/reference/`, commité avec les fiches. L'horodatage du commit fait foi.
- **Limite connue** : Open Food Facts ne connaît que peu de produits pour certaines usines (6 pour `FR-71-158-001`
  au 30/11/2026). Beaucoup de listes seront courtes ou vides ; c'est une mesure en soi.

## 2026-12-07 — Faisabilité : on continue sur les rappels alimentaires

- **Décision** : seuil de faisabilité atteint, le sujet est conservé. Le plan B (qualité de l'eau, PFAS) est abandonné.
- **Mesure officielle** : workflow `faisabilite.yml`, [exécution 47785430898](https://github.com/Ackerman-2k22/ricochet-rappels/actions/runs/47785430898),
  le 07/12/2026 à 09:00 UTC, sur les exports RappelConso V2 et Open Food Facts téléchargés à l'exécution.
  - 14 216 fiches alimentaires ; 4 883 avec une estampille FR lue ; 9 178 avec un code-barres valide.
  - **3 388 rappels reliés** à un produit d'une autre marque de la même usine (seuil : 200) :
    3 177 par l'estampille, 1 099 par le GTIN. Pour 3 363 d'entre eux, le produit existait déjà dans Open Food Facts le jour du rappel.
  - 1 023 extensions à 1-30 jours (cible du modèle) ; 1 663 usines servant au moins deux marques.
- **Règle de comptage adoptée** (proposée le 20/11/2026) : un rappel sans marque connue (2 020 fiches) ne compte
  pas dans le verdict ; il est compté à part (460 reliés). Le verdict ne dépend pas de cette règle.
- **Limite connue** : des marques mal orthographiées créent de fausses « autres marques ». Elles seront traitées
  par l'appariement flou (Splink) en couche silver ; le volume mesuré est très au-dessus du seuil.
- Retard sur le planning : la décision était prévue le 27/11/2026, elle est consignée le 07/12/2026.
