# Licences des données

## RappelConso

- Source : RappelConso V2, jeu `rappelconso-v2-gtin-espaces`, publié par la DGCCRF, la DGAL, la DGEC et la DGPR
  sur [data.economie.gouv.fr](https://data.economie.gouv.fr/explore/dataset/rappelconso-v2-gtin-espaces/).
- Licence : [Licence Ouverte 2.0 (Etalab)](https://www.etalab.gouv.fr/licence-ouverte-open-licence/).
- Copie dans ce dépôt : `data/bronze/rappels/`, fiches brutes horodatées à la collecte.

## Open Food Facts

- Source : export CSV d'[Open Food Facts](https://world.openfoodfacts.org/data).
- La base est sous [Open Database License (ODbL) 1.0](https://opendatacommons.org/licenses/odbl/1-0/),
  son contenu sous [Database Contents License (DbCL) 1.0](https://opendatacommons.org/licenses/dbcl/1-0/).
  Les images (CC-BY-SA) ne sont pas utilisées.
- Les instantanés publiés dans les Releases de ce dépôt (`off_AAAA-MM-JJ.parquet`) et toute table qui en est
  dérivée sont des bases dérivées : elles sont publiées sous **ODbL 1.0**.
  Attribution : « © les contributeurs d'Open Food Facts ».

Le fichier `data/referentiels/marques_groupes.csv` (groupes de marques calculés par Splink à partir des noms de
marques d'Open Food Facts et de RappelConso) est lui aussi une base dérivée publiée sous **ODbL 1.0**.

## Établissements agréés (DGAL)

Non utilisés pour l'instant. Leur licence doit être vérifiée avant toute republication.

## Code

Le code est sous [licence MIT](LICENSE), © les contributeurs de Ricochet. Elle ne s'applique pas aux données :
les données ci-dessus gardent leur propre licence, y compris quand le code les transforme.
