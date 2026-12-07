"""
Plugin dbt-duckdb : expose aux modèles SQL les fonctions Python de lecture (estampille, GTIN, marques).
Ainsi, dbt n'a pas de deuxième implémentation (CLAUDE.md §11). Déclaré dans dbt/profiles.yml.

Les listes renvoyées sont triées, pour que les tables silver soient identiques d'un lancement à l'autre.
"""

from dbt.adapters.duckdb.plugins import BasePlugin

from rappels.estampille import cles_usine
from rappels.gtin import gtin_valide, gtins_rappel
from rappels.marques import norm_marque


class Plugin(BasePlugin):
    def configure_connection(self, conn):
        conn.create_function(
            "cles_usine",
            lambda texte, sans_fr: sorted(cles_usine(texte, sans_fr=sans_fr)),
            ["VARCHAR", "BOOLEAN"],
            "VARCHAR[]",
        )
        conn.create_function(
            "gtins_rappel", lambda texte: sorted(gtins_rappel(texte)), ["VARCHAR"], "VARCHAR[]"
        )
        conn.create_function("gtin_valide", gtin_valide, ["VARCHAR"], "BOOLEAN")
        conn.create_function(
            "norm_marque", lambda texte: sorted(norm_marque(texte)), ["VARCHAR"], "VARCHAR[]"
        )
