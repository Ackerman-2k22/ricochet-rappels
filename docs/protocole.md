# Protocole d'évaluation

> **Brouillon du 07/12/2026, à valider en équipe avant tout entraînement.**
> Les points marqués **[À décider]** portent une proposition par défaut. Une fois validé, ce document est figé :
> tout changement ultérieur va dans « Écarts au protocole », daté, avec sa raison.
> Rédigé **avant** d'avoir regardé le moindre résultat de modèle (CLAUDE.md §6).

## 1. Question

Quand une usine est citée dans un rappel alimentaire publié le jour T, quels produits d'**autres marques** issus de
cette usine seront à leur tour rappelés entre T+1 et T+30 ? On classe ces produits dans une liste « à surveiller ».

## 2. Unités et définitions

Toutes les tables citées sont dans la couche silver (`dbt/models/silver/`).

- **Jour** : jour calendaire en France (`jour_publication`). « Même jour » et « 1 à 30 jours après » se comptent ainsi.
- **Événement** `(R, U, T)` : une fiche alimentaire R, publiée le jour T, cite l'usine U par l'un des deux chemins
  (`estampille` ou `gtin`, CLAUDE.md §4). Une fiche qui cite deux usines donne deux événements.
  Seule la version de R connue à T compte (`collecte_utc`, ou la version 1 pour l'historique).
- **Marques de R** : `marques` de la fiche. Une fiche sans marque connue ne produit **pas** d'événement
  (règle adoptée le 07/12/2026, `docs/decisions.md`).
- **Candidats** de `(R, U, T)` : les produits Open Food Facts rattachés à U dans l'instantané utilisé (§3),
  dont la marque est connue et différente de celles de R (`meme_marque` faux), et dont le GTIN n'est pas dans R.
- **Positif** : un candidat p est positif si une fiche R' publiée entre T+1 et T+30 cite U **et** concerne p :
  le GTIN de p figure dans R', ou la marque de p recoupe celles de R' (`meme_marque`).
  **[À décider]** Proposé : accepter les deux critères et mesurer chacun à part. Le critère « marque » est le seul
  possible pour les fiches sans code-barres, mais il compte positif tout produit de cette marque dans l'usine.
- **Exclusions** :
  - les fiches publiées le jour T (même jour, même incident) ne rendent aucun candidat positif ;
  - une fiche R' dont la marque recoupe celle de R n'est pas « une autre marque » : elle ne rend aucun candidat positif.
- **Fiches retirées de RappelConso** (2 constatées au 07/12/2026) : **[À décider]** Proposé : les garder.
  Elles étaient publiées, donc connues, au jour T.

## 3. Pas de fuite temporelle

- À la date T, le modèle ne voit que : les fiches publiées avant T (ou le jour T pour R lui-même), et
  l'instantané Open Food Facts **le plus récent strictement antérieur à T**.
- **Problème connu** : le premier instantané date du 19/11/2026. Pour tout événement antérieur, cette règle
  ne peut pas s'appliquer.
  **[À décider]** Proposé : pour T < 19/11/2026, utiliser le premier instantané filtré sur les produits
  **créés avant T** (`cree_utc < T`). C'est une approximation : marques et estampilles ont pu être modifiées après T.
  Elle est mesurée à part :
  - variante stricte : produits **créés et modifiés pour la dernière fois** avant T (`modifie_utc < T`) ;
  - les résultats du backtest historique sont toujours présentés avec cette réserve ;
  - seule l'évaluation du juge vivant (§6) respecte pleinement la règle.
- Les features d'un événement sont calculées uniquement à partir de ces données.

## 4. Découpage chronologique

- Pas de mélange aléatoire. Les événements sont triés par T.
- **[À décider]** Proposé : fenêtre d'entraînement **croissante**, test **par trimestre**, de 2023-T1 à 2026-T3.
  Chaque trimestre de test est évalué avec un modèle entraîné sur tous les événements dont la fenêtre
  T+30 est close avant le début du trimestre.
- Les événements de 2021-2022 servent uniquement à l'entraînement : on doit voir assez d'historique
  par usine avant de tester.
- Le réglage des hyperparamètres se fait sur le dernier trimestre de la fenêtre d'entraînement, jamais sur le test.

## 5. Modèles, références et métriques

- **Modèles, dans cet ordre** : régression logistique, puis CatBoost. SHAP explique chaque alerte en une phrase.
- **Références à battre** :
  1. toute l'usine sans tri : la liste contient tous les candidats, dans un ordre quelconque ;
  2. un tirage aléatoire parmi les candidats (moyenne sur 100 tirages, graine fixée).
- **Métriques**, calculées par événement puis moyennées :
  - **precision@10** : part de positifs parmi les 10 premiers candidats. Si un événement a moins de 10 candidats,
    on divise par leur nombre. **[À décider]** Proposé : on ne garde que les événements ayant au moins 1 candidat.
  - **jours d'avance** : jour de R' − jour de l'alerte, pour chaque positif présent dans les 10 premiers.
    L'alerte a lieu le jour T dans le backtest ; dans le juge vivant, c'est le jour du commit de la liste.
  - Rapportées aussi : nombre d'événements, de candidats et de positifs par période, pour juger la stabilité.
- **[À décider]** Seuil de succès : proposé « precision@10 du modèle supérieure aux deux références sur au moins
  3 des 4 derniers trimestres de test (2025-T4 à 2026-T3) ». Aucun objectif chiffré n'est fixé avant de connaître le taux de base.
- Tout essai est tracé dans MLflow : paramètres, métriques, date d'instantané, commit du code.

## 6. Juge vivant (décembre 2026 → mars 2027)

- Pour chaque événement, la liste « à surveiller » est publiée et horodatée par un commit ou une Release.
- On l'évalue sur les fiches R' publiées **après** l'horodatage de la liste et au plus tard à T+30.
  L'antériorité se prouve par l'horodatage du commit, jamais par `collecte_utc` (CLAUDE.md §5).
- **Démarré le 07/12/2026** avec la référence 1 (toute l'usine) : `data/listes/reference/AAAA-MM-JJ/<numero_fiche>.csv`,
  publiées par `collect_rappels.yml` dans le même commit que les fiches (décision dans `docs/decisions.md`).
  Les listes du modèle s'y ajouteront quand il existera ; celles de la référence restent évaluées comme référence.

## 7. Wording

Les listes, colonnes exposées et messages disent « à surveiller ». Jamais « dangereux », « contaminé » ni
« rappelé » pour un produit qui ne l'est pas officiellement (CLAUDE.md §2).

## 8. Écarts au protocole

_Aucun pour l'instant. Format : date, écart, raison, effet attendu sur les résultats._
