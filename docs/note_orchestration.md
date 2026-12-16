# Orchestration à la demande : Airflow ou script d'enchaînement ?

> Note du 16/12/2026, pour décision d'équipe **avant** d'écrire `docker-compose.yml`.
> Principe (CLAUDE.md §5) : l'école n'impose aucun outil ; un outil lourd doit prouver ce qu'il apporte.

## La question

CLAUDE.md prévoit que `docker compose up` lance Airflow, MLflow et Streamlit pour les traitements faits à la
demande sur nos portables. MLflow (suivi des essais du modèle) et Streamlit (restitution) ont un rôle clair.
**Faut-il Airflow pour enchaîner les traitements ?**

## Ce qu'il y a à orchestrer

**1. La partie continue, déjà sur GitHub Actions.** Collecte des rappels et listes « à surveiller » du juge vivant,
instantané hebdomadaire d'Open Food Facts, tests. Elle doit tourner quand nos portables sont éteints, en
particulier entre les blocs (CLAUDE.md §9). Elle restera sur GitHub Actions quoi qu'on décide ici.

**2. La partie à la demande, sur un portable.** Mesurée le 16/12/2026 sur un portable de 16,9 Go, avec 4 instantanés :

| Étape | Commande | Durée |
|---|---|---|
| Récupérer les instantanés OFF | `python -m rappels.collect.off_releases` | 1 s (déjà présents) |
| Couche silver | `dbt build --project-dir dbt --profiles-dir dbt` | 14 s |
| Groupes de marques (Splink) | `python -m rappels.matching.marques` | 27 s |
| **Total** | | **42 s** |

En janvier s'ajouteront la couche gold, les features et l'entraînement du modèle (suivi dans MLflow). Les listes
du modèle pour le juge vivant devront être publiées automatiquement, donc sur GitHub Actions, comme celles de la
référence aujourd'hui.

Les dépendances entre les modèles SQL sont déjà gérées par dbt.

## Les options

### A. Airflow en Docker Compose

Installation officielle d'Airflow 3.4.1 ([documentation](https://airflow.apache.org/docs/apache-airflow/stable/howto/docker-compose/index.html)) :

- 7 services (planificateur, processeur de DAG, serveur d'API et interface, worker, triggerer, initialisation,
  Postgres), plus Redis, avec l'exécuteur Celery ;
- « at least 4GB memory for the Docker Engine (ideally 8GB) » ;
- présentée comme utile « for learning and exploration », et « not designed to be used in production ».

**Ce qu'Airflow apporterait :** une interface qui montre chaque exécution et ses journaux, des dépendances
explicites entre étapes, des reprises automatiques, la relance d'une période passée. C'est aussi une compétence
recherchée en Data Engineering et en MLOps.

**Ce qu'il coûterait ici :**
- il ne tourne que quand le portable est allumé : il **ne peut pas remplacer GitHub Actions** pour la partie
  continue, et ferait une deuxième orchestration à maintenir à côté ;
- 4 à 8 Go de mémoire réservés à Docker, sur des portables dont nous ne connaissons pas encore la RAM
  (question ouverte, CLAUDE.md §12). Sur un portable de 8 Go (mode « léger »), c'est la moitié ou la totalité ;
- il orchestrerait aujourd'hui trois commandes qui durent 42 s en tout.

### B. Un script d'enchaînement, plus GitHub Actions inchangé

Une commande `python -m rappels.pipeline` qui :

- enchaîne les étapes dans l'ordre et s'arrête à la première erreur ;
- affiche la durée de chaque étape ;
- se relance sans risque, car chaque étape est déjà idempotente ;
- tourne à l'identique sur les trois portables et dans GitHub Actions.

**Ce qu'il apporte :** aucune infrastructure, aucune mémoire réservée, rien de plus à installer que le venv.
L'entraînement du modèle écrira dans MLflow directement par son API Python.

**Ce qu'il n'apporte pas :** pas d'interface des exécutions, pas de reprise automatique (on relance à la main).

### C. Un orchestrateur plus léger (Dagster, Prefect…)

Non évalué dans cette note. À étudier seulement si l'équipe veut une interface d'orchestration sans le coût d'Airflow.

## Recommandation : option B

- La partie continue reste sur GitHub Actions dans tous les cas ; Airflow n'en remplacerait rien.
- La partie à la demande dure moins d'une minute aujourd'hui ; 4 à 8 Go de mémoire pour l'orchestrer est
  disproportionné au regard de nos ressources.
- `docker-compose.yml` se réduirait à MLflow et Streamlit.

**On reviendrait sur ce choix si :**
- la chaîne à la demande devient longue et fragile (étapes qui échouent souvent, besoin de reprises partielles) ;
- ou l'équipe fait d'Airflow un **objectif d'apprentissage**. Dans ce cas, le présenter comme démonstration
  d'orchestration (un DAG qui appelle les mêmes commandes), pas comme pièce nécessaire du pipeline.

## À trancher par l'équipe

1. Option A, B ou C ?
2. Airflow est-il un objectif d'apprentissage pour l'un de nous (Data Engineering, MLOps) ?
3. Si A : quel portable l'héberge, avec combien de RAM ?
