# CLAUDE.md — Projet Rappels alimentaires

Ce fichier sert de mémoire à Claude Code pour ce dépôt. Lis-le en entier avant toute tâche.
Quand une décision change, mets ce fichier à jour dans le même commit.

## 1. Le projet en une phrase

Quand une usine est rappelée, quels autres produits faut-il surveiller ?
Pour chaque rappel alimentaire publié en France, on retrouve les produits **d'autres marques**
fabriqués dans **la même usine** (même estampille sanitaire). On les classe dans une liste « à surveiller ».

- Thème : sécurité alimentaire et rappels de produits.
- Cadre : projet Data de groupe en alternance. Il doit couvrir tout le cycle : collecte → stockage → traitement → modélisation → restitution.
- Équipe : Rowane (Data Engineer · BI), Franck (AI Engineer · MLOps), Annie (génie logiciel · management des SI).
- Échéance : présentation la semaine du 8 mars 2027.
- Sujet retenu le 17 novembre 2026, confirmé le 7 décembre 2026 par le test de faisabilité (voir §8). Le plan B (qualité de l'eau, PFAS) est abandonné.

### Ce qui existe déjà, et ce qui manque
- Des applications (Raptoo, VérifConso…) répondent à « ce code-barres est-il rappelé ? ».
- Aucun outil ouvert, à notre connaissance, ne relie **les marques entre elles par l'usine**. C'est notre apport. Ne pas reconstruire un simple « vérificateur de code-barres ».

### Exemple de référence (à utiliser dans les tests et démos)
Le 1er octobre 2026, cinq marques de filets de poulet ont été rappelées le même jour pour suspicion de salmonelle.
Elles portaient toutes l'estampille `FR 71.158.001 CE`.

## 2. Règles non négociables

1. **Wording** : un produit est « à surveiller », **jamais** « dangereux », « contaminé » ni « rappelé » s'il ne l'est pas officiellement. Cette règle vaut partout : UI, README, noms de colonnes exposées, messages de commit visibles.
2. **Pas de données personnelles.** On travaille sur des produits et des usines, pas sur des personnes. Ne jamais ajouter de source qui en contient.
3. **Pas de fuite temporelle.** À la date d'un rappel, le modèle ne voit que ce qui était connu ce jour-là (voir §6).
4. **Pas de chiffre inventé.** Toute valeur affichée (ROI, volume, taux) vient d'une mesure du pipeline ou d'une source citée.
5. **Licences respectées** (voir §3). Les données dérivées d'Open Food Facts restent publiques, sous ODbL.
6. **0 € de budget.** Aucun service payant. Aucun serveur permanent.

## 3. Sources de données

| Source | Contenu utile | Accès | Licence |
|---|---|---|---|
| RappelConso V2 (DGCCRF, DGAL) | date de publication, marque, catégorie, motif, GTIN (depuis nov. 2024), marque de salubrité (estampille) | export CSV ~26 Mo sur data.gouv.fr, API Opendatasoft sur data.economie.gouv.fr (jeu `rappelconso-v2-gtin-espaces`) | Licence Ouverte 2.0 |
| Open Food Facts | code (GTIN), brands, emb_codes, emb_codes_tags, categories, countries, created_t, last_modified_t | `https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz` (1,54 Go gz au 19/11/2026, taille décompressée non mesurée, export quotidien) | ODbL (base), CC-BY-SA (images) |
| Établissements agréés (DGAL) | numéro d'agrément, raison sociale, commune, activité | listes publiées par le ministère de l'Agriculture | **à vérifier** avant toute republication |

Points d'attention :
- **Ne jamais décompresser l'export OFF sur disque.** DuckDB le lit directement en `.csv.gz` avec `delim='\t', quote='', all_varchar=true, ignore_errors=true`.
- Alternative à évaluer : l'export Parquet d'Open Food Facts publié sur Hugging Face. Il est plus léger à lire. Garder celui qui donne les mêmes comptages pour moins de temps.
- Open Food Facts décrit **le présent**. Pour le backtest, il faut des **instantanés hebdomadaires** datés (voir §5).
- RappelConso V2, vérifié le 20/11/2026 sur l'API (`https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/<id>`, réponses gzippées : `curl --compressed`) :
  - Jeu à utiliser : `rappelconso-v2-gtin-espaces`, une ligne par fiche (19 284 fiches, `numero_fiche` unique). **Pas** `rappelconso-v2-gtin-trie` : une ligne par GTIN, et les produits sans code-barres en sont absents (souvent les produits estampillés vendus à la coupe).
  - Colonnes utiles : `numero_fiche`, `date_publication` (ISO 8601 avec fuseau), `categorie_produit`, `marque_produit`, `marque_salubrite`, `identification_produits`, `motif_rappel`. L'export CSV commence par un BOM.
  - Le jeu complet n'a **pas** de colonne `gtin`. Les GTIN sont dans `identification_produits` : `GTIN$lot$type de date$date$…`, produits séparés par des virgules. Seul le premier champ est un GTIN ; les lots font souvent 8 à 10 chiffres.
  - Catégorie : filtrer sur `alimentation`. Un simple « contient aliment » garde aussi « bébés-enfants (hors alimentaire) ».
  - `marque_produit` vaut « sans marque » (ou « sans », « neutre »…) dans plus de 1 700 fiches alimentaires.
  - Des fiches peuvent être **retirées** de RappelConso après publication ; la couche bronze les garde. Au 16/12/2026 : 27 fiches retirées, dont 24 alimentaires **republiées sous un nouveau numéro** (même marque, même libellé, quelques jours plus tard : fiches des 2-4/12 republiées le 10/12) et 3 hors alimentation. Correspondances : `data/sante/republications.csv`. **Piège pour le modèle** : une republication tardive ressemble à un nouveau rappel ; elle doit être datée par la première publication (décision à inscrire au protocole).
  - Le script de faisabilité détecte quand même les colonnes par motif et écrit ce qu'il a trouvé dans `colonnes_detectees.txt`.

## 4. Clé de jointure : l'estampille sanitaire

Format français : `FR dd.ccc.eee CE`, soit département (2 chiffres, `2A`/`2B` ou `97x`), commune (3 chiffres) et établissement (3 chiffres).
Une même usine s'écrit de plusieurs façons : `FR 71.158.001 CE`, `fr-71-158-001-ce`, `FR71158001`, `71.158.001`…

- Clé canonique : `FR-DD-CCC-EEE` (exemple : `FR-71-158-001`). Dans les DOM, le département a 3 chiffres et la commune 2 : `fr 974.07.018 ce` → `FR-974-07-018`. Les 8 caractères forment toujours code INSEE de la commune + établissement ; la clé est calculée à partir d'eux, quel que soit le découpage écrit.
- Regex de référence (dans `src/rappels/estampille.py`, insensible à la casse) : `FR` ou `FRANCE`, puis `97d` + 2 chiffres (DOM) ou `dd`/`2A`/`2B` + 3 chiffres, puis 3 chiffres non suivis d'un chiffre. Séparateurs acceptés : espace, `.`, `,`, `-`, `_`. Elle lit 4 483 des 6 001 champs remplis (fiches alimentaires, 20/11/2026).
- Forme sans `FR` (`28-177-002`, 365 fiches) : acceptée **seulement** dans `marque_salubrite` de RappelConso, et seulement si le code est seul dans le champ, sinon `pl 04.621.801` serait lu comme français. Comptée à part.
- Non lus, volontairement : établissement sur 2 ou 4 chiffres (`fr 12.264.04`, `fr 42 165 0006`), ordre inversé (`ce 22.389.003 fr`), codes emballeur `EMB 71158`.
- Toutes les regex de parsing sont en `re.ASCII` : sans lui, `\d` accepte les chiffres non latins, et OFF contient des saisies comme `fr-৪1-181-001-ec` (4 bengali). Trouvé par le test dbt `cle_usine_canonique` le 07/12/2026, sans effet sur les comptages de faisabilité.
- GTIN : clé de contrôle GS1 vérifiée. Les codes à 12-13 chiffres commençant par `2`, `02` ou `04` (produits pesés en rayon) ne servent pas de clé de jointure : ils ne sont pas uniques d'un magasin à l'autre.
- Les estampilles étrangères (`ES`, `DE`, `IT`…) sont hors périmètre de la V1. Elles sont comptées à part, pas jetées.
- Deux chemins pour relier un rappel à une usine :
  1. **estampille** lue dans la fiche RappelConso ;
  2. **GTIN** de la fiche → produit Open Food Facts → ses `emb_codes`.
  Toujours garder une colonne `chemin` (`estampille` | `gtin`) pour mesurer chaque chemin séparément.
- Splink sert à l'appariement flou (marques mal orthographiées, produits sans code). Il ne remplace pas la clé d'estampille quand elle existe.
  - Depuis le 07/12/2026 : `python -m rappels.matching.marques` (après `dbt build`) regroupe les 7 757 clés de marque rattachées à une usine et écrit `data/referentiels/marques_groupes.csv` (commité, ODbL). `rappels.marques.meme_marque` en tient compte partout : script de faisabilité, listes du juge vivant.
  - Comparaisons : clé sans articles (exacte, 2 fautes si 10 lettres et plus, 1 faute, Jaro-Winkler 0,92 / 0,85), mots en commun, usines en commun. Blocage : usine partagée, 4 premières ou 4 dernières lettres. Seuil 0,8, plus regroupement systématique des clés identiques sans articles (« coop » / « lacoop »).
  - Mesure du 07/12/2026 : 582 groupes (1 322 clés). Contrôle à la main de 40 groupes au hasard : 39 corrects. Erreurs connues : mots génériques partagés (`pasta di angelo` / `pasta di lorenzo`). Non regroupé : `etal du volailler` / `l'état du volaillier` (une faute dans chaque mot).
  - Effet sur les listes (instantané du 30/11) : 674 lignes « à surveiller » en moins, 33 fiches qui n'étaient reliées qu'à cause d'une faute de frappe (`metzger-muller` / `Metzger Mueller`, `häagen-dazs` / `HÄÄGENE-DAZS`).
  - À relancer après chaque nouvel instantané OFF qui apporte des marques ; la relance n'est pas encore automatisée.
  - Mise à jour du 16/12/2026 sur 4 instantanés (23/11 → 15/12) : 7 778 clés, 589 groupes (1 346 clés). Contrôle à la main des 17 groupes nouveaux ou modifiés : 15 corrects, 1 faux (cinq marques « P'tit … » distinctes fusionnées : `leptitnormand`, `ptitbrasse`, `ptitgourmand`, `ptitonctueux`, `ptitsouper`), 1 douteux (`nicoviande` / `novoviande`). Effet sur les listes « à surveiller » : aucun.
  - Résultat reproductible depuis le 16/12/2026 : graine fixe pour l'échantillonnage des u, et forme écrite représentative de chaque clé choisie sans dépendre de l'ordre de lecture (avant, deux lancements pouvaient donner 1 à 2 groupes de différence).
- Hors périmètre : un fournisseur d'ingrédient commun à plusieurs usines (cas Danone et lait infantile). On relie par **l'usine de fabrication** uniquement.

## 5. Architecture et environnement

Contrainte : 3 portables personnels, pas de serveur, 0 €. Deux modes d'exécution :

### En continu : GitHub Actions (dépôt **public**)
- `collect_rappels.yml` : toutes les heures, à la **minute 17** (`17 * * * *`) pour éviter la congestion du début d'heure. Il lance `src/rappels/collect/rappelconso.py` (bibliothèque standard seule) :
  - Il relit les fiches publiées sur 30 jours glissants, ou depuis 2 jours avant la dernière collecte si le workflow a été interrompu plus longtemps. Cela rattrape aussi les fiches modifiées.
  - Il écrit seulement les couples `(numero_fiche, numero_version)` absents, dans `data/bronze/rappels/date=YYYY-MM-DD/rappels_YYYYMMDDTHHMMSSZ.jsonl.gz`. La date est celle de la **collecte** (UTC) et chaque fiche porte `_collecte_utc`.
  - Le premier lancement récupère tout l'historique (19 284 fiches, 5,8 Mo compressé au 20/11/2026). Le JSONL non compressé ferait 47 Mo, d'où le gzip.
  - Les fichiers sont commités dans le dépôt. Ensuite, c'est très petit : 5 à 6 rappels par jour.
  - Depuis le 07/12/2026, le même workflow publie, pour chaque nouvelle fiche alimentaire, la liste « à surveiller » de la référence « toute l'usine » (`python -m rappels.listes`) dans `data/listes/reference/AAAA-MM-JJ/<numero_fiche>.csv`, dans le même commit. Instantané OFF le plus récent **strictement antérieur** au jour de publication. Une fiche sans candidat reçoit une liste vide (en-tête seul). Format CSV, par exception à « Parquet partout » : ces listes doivent se lire et se vérifier directement sur GitHub.
- `snapshot_off.yml` : **un instantané par semaine ISO** (semaine de la date d'export), avec deux tentatives par jour (`23 4,16 * * *`), parce que GitHub ne déclenche pas toujours les exécutions planifiées. Il lance `src/rappels/collect/off_snapshot.py` : DuckDB lit l'export OFF en streaming, garde **toutes les lignes** mais **uniquement les colonnes utiles**, et écrit un Parquet zstd.
  - Le fichier est daté par l'en-tête `Last-Modified` de l'export (`off_YYYY-MM-DD.parquet`, Release `off-YYYY-MM-DD`). Il est publié comme **asset de GitHub Release** (limite 2 Go par fichier).
  - Mesure du 20/11/2026 : 4 922 927 produits, 144 Mo, 35 s sur un portable.
  - Si une Release de la même semaine ISO a déjà son asset, le workflow s'arrête avant le téléchargement (environ 15 s). Il ne commite jamais de gros fichier dans le dépôt (limite 100 Mo par fichier, historique git qui gonfle).
- `faisabilite.yml` : déclenchement manuel (`workflow_dispatch`). Il lance `scripts/test_faisabilite.py` sur les vrais exports et publie `rapport/` en artefact.
- `ci.yml` : à chaque push sur `main` et à chaque PR, il lance `ruff check`, `ruff format --check` et `pytest` (Python 3.11, la version minimale).
- `sante.yml` : deux fois par jour (`41 6,18 * * *`), `python -m rappels.sante` (bibliothèque standard seule). Indicateurs (fraîcheur de la collecte, fiches non collectées, listes manquantes, instantané de la semaine, workflows désactivés, CI de `main`, délai de collecte, part des estampilles lues, jours sans rappel alimentaire), historique dans `data/sante/indicateurs.jsonl`. **Alerte** : issue « [santé] » refermée automatiquement quand le problème disparaît, et workflow en échec (mail de GitHub). **Revue** : issue ouverte une fois, fermée par un humain. Tant qu'une issue est ouverte, les cas nouveaux y sont ajoutés en commentaire (depuis le 25/12/2026). Que faire : `docs/exploitation.md`.
  - Alerte « aucun rappel alimentaire depuis plus de 4 jours » (25/12/2026) : le 14 → 21/12/2026, l'API n'a publié aucune fiche alimentaire pendant 6,9 jours (vérifié sur rappel.conso.gouv.fr : vrai creux, pas une panne). Seuil choisi sur l'historique : 7 écarts de plus de 4 jours de 2021 à 2026, un long week-end fait au plus 3,7 jours. Elle sert surtout à repérer un renommage de la catégorie `alimentation`, qui viderait le juge vivant sans autre alerte.
- `benchmark.yml` : à la demande (ou push hors `main` qui modifie le banc d'essai), banc d'essai Spark / DuckDB sur le runner Linux standard ; résultats en artefact.

Pièges GitHub Actions à respecter :
- Intervalle minimal de 5 min ; les exécutions planifiées peuvent être retardées ou sautées.
- Mesure du 20 au 23/11/2026 : la collecte « horaire » n'a été déclenchée que **9 fois en 60 h** (une fois toutes les 4 à 8 h). L'instantané du lundi 23/11 à 04:23 n'a **jamais** été déclenché ; il a été lancé à la main.
  - Aucune fiche n'est perdue, grâce à la fenêtre de 30 jours.
  - En revanche, `_collecte_utc` peut retarder de 8 h sur `date_publication`. Ce retard s'ajoute avant la publication d'une liste « à surveiller » : un rappel suivant publié avant le commit de la liste ne compte pas pour le juge vivant.
  - Pour l'antériorité, comparer l'horodatage du commit ou de la Release de la liste à `date_publication` du rappel suivant, jamais à `_collecte_utc`.
- Les workflows planifiés ne tournent **que depuis la branche par défaut**.
- Sur un dépôt public, les workflows planifiés sont **désactivés après 60 jours sans activité** du dépôt. Le commit horaire des rappels maintient l'activité. Ne pas le supprimer.
- Runner Linux standard (dépôt public) : 4 vCPU, 16 Go de RAM, ~14 Go de SSD. Le snapshot OFF doit tenir dedans : streaming, pas de décompression.
- Chaque workflow doit être **idempotent** : relancé deux fois, il ne crée pas de doublon. Dédupliquer sur `(numero_fiche, numero_version)`, pour garder aussi les modifications de fiche.
- Pas de secret nécessaire : toutes les sources sont publiques. Ne jamais commiter de jeton.

### À la demande : nos portables
- `docker compose up` lance Airflow (orchestration des traitements batch), MLflow (suivi des essais) et Streamlit (restitution). **Airflow à confirmer** : `docs/note_orchestration.md` recommande un script d'enchaînement à la place (décision d'équipe en attente).
- Les données lourdes sont téléchargées depuis les Releases dans `data/` (gitignoré, sauf `data/bronze/rappels/`).
- Prévoir un mode « léger » qui tourne sur un portable de 8 Go de RAM : DuckDB avec `memory_limit`, et un échantillon d'Open Food Facts pour le développement.

### Couches médaillon
| Couche | Contenu | Outils |
|---|---|---|
| Bronze | fichiers bruts horodatés, jamais modifiés | Parquet, Delta Lake (historique des instantanés OFF, time travel) |
| Silver | estampilles normalisées, produits dédupliqués, appariement flou, tests de qualité | dbt-duckdb, Splink (Spark écarté le 16/12/2026, voir ci-dessous) |
| Gold | graphe usines ↔ produits ↔ marques ↔ rappels, features, listes « à surveiller » | DuckDB |
| Restitution | appli de recherche par produit/usine, tableau de bord | Streamlit (front unique) |

### Couche silver (dbt-duckdb, depuis le 07/12/2026)
- Projet dans `dbt/` ; lancer depuis la racine : `dbt build --project-dir dbt --profiles-dir dbt` (`--target leger` : 1 thread, `memory_limit` 3 Go). Base : `data/rappels.duckdb`.
- Les modèles SQL appellent les fonctions Python `cles_usine`, `gtins_rappel`, `gtin_valide` et `norm_marque`, enregistrées par le plugin `rappels.silver_udf` : aucune deuxième implémentation en SQL.
- Tables :
  - `silver_rappels` : une ligne par version de fiche alimentaire, avec `collecte_utc` et `jour_publication` (jour en France) ;
  - `silver_rappels_usines` et `silver_rappels_gtins` : usines et codes-barres de chaque version ;
  - `silver_off_produits` et `silver_off_usines` : produits OFF portant une estampille FR, **par instantané** (`date_instantane`).
- Tests dbt : clés non nulles, version de fiche unique, produit unique par instantané, format de la clé d'usine, exemple de référence (5 marques sous `FR-71-158-001` le 01/10/2026).
- `python -m rappels.collect.off_releases` télécharge les instantanés depuis les Releases et reprend après une coupure réseau (`--derniers N` en mode léger).
- Sur l'instantané `off-2026-11-30` : 68 112 produits avec estampille FR, 5 257 usines ; `dbt build` complet en 19 s sur un portable.
- Contrôle du 07/12/2026 face au rapport officiel de faisabilité : 14 218 fiches contre 14 216 (les 2 fiches retirées de l'API), 4 884 avec estampille FR contre 4 883, 375 écrites sans FR dans les deux.

### Outils écartés : ne pas les réintroduire sans décision d'équipe
Principe (16/12/2026) : l'école n'impose aucun outil. Chaque technologie se justifie par nos besoins et nos ressources (0 €, 3 portables, GitHub Actions) ; un outil lourd doit prouver ce qu'il apporte.
- **MinIO** : la version communautaire n'est plus distribuée ni maintenue depuis fin 2025, et son dépôt est archivé.
- **PostgreSQL** : DuckDB suffit pour la couche gold.
- **Kafka** : 5 à 6 rappels par jour ne justifient pas de streaming.
- **Neo4j** : le graphe tient en tables DuckDB.
- **Great Expectations** : les tests dbt suffisent.
- **Spark** : perd le banc d'essai face à DuckDB (voir ci-dessous et `docs/benchmark_spark_duckdb.md`).

**Spark : écarté le 16/12/2026** par le banc d'essai prévu (`docs/benchmark_spark_duckdb.md`), selon la règle « on garde Spark seulement s'il gagne ou s'il est exigé par la grille ». Il ne gagne pas, et l'école n'impose aucun outil : la décision est définitive.
- Tâche : normalisation de l'historique OFF (4 instantanés, 19,8 M lignes lues), mêmes UDF Python dans les deux moteurs, résultats identiques (sommes de contrôle).
- Runner Linux de GitHub Actions : DuckDB 2,9 s contre 16,6 s pour Spark (démarrage compris), 316 Mo contre 3,7 Go de mémoire au pic.
- Portable Windows : Spark échoue 3 fois sur 3 sur la tâche complète (workers Python qui plantent dès qu'une UDF est suivie d'un dédoublonnage et d'une écriture).
- Relancer le banc si le volume change d'ordre de grandeur : workflow `benchmark.yml` ou `scripts/benchmark_spark_duckdb.py`, sous Linux, jamais sur les portables Windows.
- Piège : une configuration Hadoop locale (`HADOOP_HOME`) peut faire de HDFS le système de fichiers par défaut ; forcer `spark.hadoop.fs.defaultFS=file:///`.

## 6. Modèle et protocole d'évaluation

- **Cible** : quand une usine est citée dans un rappel à la date T, un produit d'une **autre marque** issu de cette usine sera-t-il rappelé entre T+1 et T+30 jours ?
- **Exclusions** : les rappels publiés **le même jour pour le même incident** ne comptent pas comme positifs, car les prédire ne vaut rien.
- **Modèles, dans cet ordre** : régression logistique, puis CatBoost. SHAP pour expliquer chaque alerte en une phrase.
- **Motifs de rappel** : classés par règles (listeria, salmonelle, E. coli, corps étranger, allergène non déclaré, etc.). Un LLM ne traite **que le résidu** non classé, et son résultat est stocké pour ne pas être recalculé.
- **Features** : uniquement à partir des données connues à T. On utilise l'instantané OFF **le plus récent antérieur à T**, jamais l'export du jour.
- **Backtest** : chronologique, en fenêtre glissante, sans mélange aléatoire.
- **Références à battre** :
  1. toute l'usine sans tri ;
  2. un produit tiré au hasard dans l'usine.
- **Métriques** : précision sur les 10 premiers (precision@10) et jours d'avance (date du rappel réel − date de l'alerte).
- **Juge vivant** : de décembre 2026 à mars 2027, les listes publiées **avant** chaque nouveau rappel sont horodatées et figées (commit ou Release). Ce sont elles qu'on évalue en mars.
  Démarré le 07/12/2026 avec la référence « toute l'usine » (voir §5 et `docs/decisions.md`) ; les listes du modèle s'y ajouteront quand il existera.
- Le protocole est écrit dans `docs/protocole.md` **avant** de regarder les résultats. Tout écart au protocole est noté dans ce fichier, daté.
- Brouillon du 07/12/2026 dans `docs/protocole.md`, **à valider en équipe** (points « [À décider] »). Point dur : le premier instantané OFF date du 19/11/2026, donc la règle « instantané antérieur à T » ne vaut pas pour le backtest historique ; proposition : produits créés avant T (`cree_utc`), avec une variante stricte sur `modifie_utc`.
- Tout essai est tracé dans MLflow : paramètres, métriques, version des données (date d'instantané).

## 7. Valeur et cas d'usage

- Formule : valeur ≈ rappels annoncés × jours d'avance × coût d'un jour d'exposition.
- Le backtest mesure les deux premiers termes. Le coût d'un jour d'exposition sera chiffré avec un professionnel de la qualité : **ne pas l'inventer**.
- Utilisateurs : un foyer (scan d'un produit), une cuisine collective (cantine, Ehpad, hôpital), un responsable qualité (usines de ses fournisseurs), la presse et les associations (carte des usines qui concentrent les rappels).
- Cas réel cité : Chavegrand, été 2025 : une estampille (`FR 23.117.001`), plusieurs marques, des produits en vente jusqu'au 9 août, 21 cas de listériose dont 2 décès. On ne prétend pas que l'outil les aurait évités.

## 8. Décision de faisabilité (prévue le 27/11, consignée le 07/12/2026)

**Décidé le 07/12/2026 : seuil atteint (3 388 rappels reliés, exécution officielle de `faisabilite.yml`), on continue. Plan B abandonné.** Détail dans `docs/decisions.md`.

- `test_faisabilite.py` tourne sur les vrais exports.
- **Seuil** : au moins **200 rappels** reliés à un produit d'une autre marque issu de la même usine → on continue. Sinon → plan B.
- Ce seuil mesure la **faisabilité** (assez d'exemples pour entraîner et valider), **pas** le volume Big Data.
- Plausibilité : en 2023, viande, lait et poisson faisaient 1 161 rappels sur 2 023. Il suffirait qu'environ 4 % des rappels estampillés soient reliés.
- Sorties attendues dans `rapport/` : `rapport.json` (comptages et verdict), `rappels_relies.csv`, `extensions_30j.csv`, `colonnes_detectees.txt`.
- Règle de comptage adoptée le 07/12/2026 : un rappel « sans marque » (2 009 fiches) ne peut pas être relié à une « autre » marque. Il est compté à part (`3_hors_verdict_…`) et n'entre pas dans le verdict.
- Premier lancement sur les vrais exports le 20/11/2026, en local (RappelConso du 20/11, OFF du 19/11), en 49 s. Mesure préliminaire, confirmée par l'exécution officielle du 07/12 :
  - 14 107 fiches alimentaires, dont 4 848 avec une estampille FR lue et 9 150 avec un code-barres valide.
  - **3 368** rappels reliés à un produit d'une autre marque : 3 157 par l'estampille et 1 097 par le GTIN (une fiche peut passer par les deux chemins). Pour 3 343 d'entre eux, le produit existait déjà dans OFF le jour du rappel.
  - 1 004 extensions entre 1 et 30 jours, 1 663 usines servant au moins 2 marques.
- Limites vues en contrôlant un échantillon à la main :
  - Des fautes de frappe créent de fausses « autres marques » (`etal du volailler` / `L'état du Volaillier`, `saveurs des mauges` / `Saveur Des Mauges`). C'est le rôle de Splink.
  - OFF ne connaît beaucoup d'estampilles que par `emb_codes_tags` (129 254 produits sans `emb_codes`). Il faut lire les deux champs.

## 9. Planning

| Période | Bloc | Livrable |
|---|---|---|
| sept. → 17 nov. 2026 | Exploration | sujet choisi, état de l'art, cadrage |
| 18 → 27 nov. | Test et décision | dépôt public, collecte automatique, comptages, décision |
| 7 → 18 déc. | Pipeline | bronze, silver, appariement, qualité |
| 4 → 22 janv. 2027 | Modèle | gold, modèle, backtest |
| 8 → 19 févr. | Restitution | appli, tableau de bord, gouvernance |
| sem. du 8 mars | Présentation | résultats face au juge vivant |

Entre les blocs (périodes en entreprise), seuls les workflows GitHub Actions tournent. **Chaque semaine d'instantané OFF manquée est perdue.** Une exécution planifiée que GitHub ne déclenche pas n'envoie aucune alerte : depuis le 16/12/2026, `sante.yml` vérifie l'instantané de la semaine dès le mercredi et ouvre une issue (voir `docs/exploitation.md`). Si `sante.yml` lui-même ne tourne plus, plus rien ne prévient : jeter un œil chaque semaine à la dernière ligne de `data/sante/indicateurs.jsonl`.

## 10. Structure du dépôt (cible)

```
.
├── CLAUDE.md
├── README.md                  # présentation publique, wording « à surveiller »
├── LICENSE                    # code sous MIT ; données dérivées OFF sous ODbL (voir DATA_LICENSE.md)
├── DATA_LICENSE.md
├── .github/workflows/
│   ├── collect_rappels.yml
│   ├── snapshot_off.yml
│   ├── faisabilite.yml
│   └── ci.yml
├── docker-compose.yml         # airflow, mlflow, streamlit
├── pyproject.toml
├── src/rappels/
│   ├── collect/               # clients RappelConso, OFF, DGAL
│   ├── estampille.py          # parsing et normalisation (une seule implémentation)
│   ├── gtin.py, marques.py    # codes-barres et marques (une seule implémentation)
│   ├── silver_udf.py          # plugin dbt-duckdb : ces fonctions appelables en SQL
│   ├── matching/              # Splink
│   ├── features/
│   ├── models/
│   └── app/                   # Streamlit
├── dbt/                       # modèles silver et gold (dbt-duckdb)
├── dags/                      # Airflow
├── scripts/test_faisabilite.py
├── tests/
├── docs/
│   ├── protocole.md
│   ├── benchmark_spark_duckdb.md
│   └── decisions.md           # journal des décisions, daté
└── data/                      # gitignoré sauf data/bronze/rappels/ et data/listes/ (juge vivant)
```

## 11. Conventions de code

- Python 3.11+, gestion des dépendances dans `pyproject.toml`. Format avec `ruff format`, lint avec `ruff check` (configuration dans `pyproject.toml`).
- On travaille dans un venv `.venv` à la racine (gitignoré) : `python -m venv .venv`, puis `pip install -e ".[dev]"`. pytest trouve `src/` et `scripts/` grâce à `pythonpath` dans `pyproject.toml`.
- Depuis le 07/12/2026, le parsing vit dans `rappels.estampille`, `rappels.gtin` et `rappels.marques`. `scripts/test_faisabilite.py` les importe (il faut `pip install -e .`) et dbt les appelle via `rappels.silver_udf`.
- **Une seule fonction de normalisation d'estampille** (`src/rappels/estampille.py`), réutilisée partout (script, dbt via UDF ou macro, Splink). Testée avec les variantes de §4.
- Tests avec `pytest`. Tout parsing (estampille, GTIN, dates) a des tests unitaires avec de vrais exemples tirés des données.
- Données : Parquet partout, dates en ISO 8601 et en UTC. Les colonnes sont en `snake_case` français ou anglais, mais cohérentes au sein d'une table.
- Le code et les commentaires sont en français ou en anglais, au choix de chaque module, sans mélanger dans un même fichier. La doc utilisateur est en français.
- Aucun chemin absolu, aucun secret, aucun fichier > 50 Mo dans git.
- Les commits sont petits et descriptifs. Les branches de travail sont fusionnées par PR vers `main`, puisque les workflows planifiés ne tournent que sur `main`.

## 12. Questions ouvertes

- [ ] Licence des listes DGAL : peut-on les republier ?
- [x] Identifiant exact du jeu de données de l'API RappelConso V2 : `rappelconso-v2-gtin-espaces` (voir §3).
- [ ] Pagination de l'API RappelConso V2 pour la collecte horaire (curseur sur `date_publication` ?).
- [x] Taille réelle du Parquet hebdomadaire OFF une fois les colonnes réduites : 144 Mo (export du 19/11/2026).
- [ ] Fiches retirées et republiées de RappelConso : repérées par `sante.yml` depuis le 16/12/2026 ; reste à décider dans le protocole comment le modèle les traite (proposition : dater un rappel republié par sa première publication).
- [x] Licence du code : MIT, « Les contributeurs de Ricochet » (07/12/2026). Les données gardent leurs licences (`DATA_LICENSE.md`).
- [x] Grille d'évaluation de l'école : il n'y en a pas, aucun outil n'est imposé (16/12/2026). Les technologies se choisissent sur nos besoins et nos ressources.
- [ ] RAM et OS de chaque portable, pour calibrer le mode léger.
- [ ] Orchestration à la demande : Airflow, script d'enchaînement ou orchestrateur léger ? Note du 16/12/2026 : `docs/note_orchestration.md` (recommandation : script).
- [ ] Entretien avec un professionnel de la qualité, pour chiffrer le coût d'un jour d'exposition.
