"""Lance les requêtes SQL avec DuckDB sur les tables exportées de Dataiku.

Mettre les 4 exports CSV dans le dossier export_dataiku/, puis lancer depuis
la racine du projet : python sql/lancer_requetes.py
"""
import sys
from pathlib import Path

import duckdb

TABLES = ["referentiel_corrige", "contrats_prepares", "procedures_ouvertes", "indicateurs_historique"]
TEXTES = {"siren": "VARCHAR", "siren_verifie": "VARCHAR", "siren_retenu": "VARCHAR", "siren_propose": "VARCHAR"}


def main():
    """Charge les 4 tables, puis affiche le résultat de chaque requête."""
    exports = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("export_dataiku")
    base = duckdb.connect()
    for table in TABLES:
        lu = base.read_csv(str(exports / f"{table}.csv"))
        types = {col: TEXTES[col] for col in lu.columns if col in TEXTES}
        base.register(table, base.read_csv(str(exports / f"{table}.csv"), dtype=types))
    for fichier in sorted(Path(__file__).parent.glob("*.sql")):
        print(f"\n{fichier.name}")
        print(base.sql(fichier.read_text(encoding="utf-8")))


main()
