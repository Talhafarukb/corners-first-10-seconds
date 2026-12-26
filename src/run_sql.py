"""Run a numbered SQL file and save every result as a CSV file.

In the SQL files, each query starts with a line like:  -- name: missing_values
That name becomes the CSV file name. Anything above the first name is run
as a script, which is how we build tables.

Usage: python src/run_sql.py 01_data_checks.sql stage1
"""
import math
import re
import sqlite3
import sys

import pandas as pd

from config import DB_PATH, OUTPUT_DIR, SQL_DIR


def split_queries(sql_text):
    """Return a list of (name, query) pairs."""
    parts = re.split(r"^-- name: (\w+)\s*$", sql_text, flags=re.MULTILINE)
    # parts = [text before first name, name, query, name, query, ...]
    return list(zip(parts[1::2], parts[2::2]))


def add_log_functions(connection):
    """Some SQLite versions do not include LN and EXP. Add them if they are missing."""
    try:
        connection.execute("SELECT LN(1), EXP(0)")
    except sqlite3.OperationalError:
        connection.create_function("LN", 1, lambda v: None if v is None else math.log(v))
        connection.create_function("EXP", 1, lambda v: None if v is None else math.exp(v))


def build_tables(connection, sql_file):
    """Run the part of a SQL file that comes before its first named query."""
    add_log_functions(connection)
    sql_text = (SQL_DIR / sql_file).read_text(encoding="utf-8")
    connection.executescript(re.split(r"^-- name: ", sql_text, flags=re.MULTILINE)[0])


def main(sql_file, output_folder):
    sys.stdout.reconfigure(encoding="utf-8")  # so Windows can print names like "Schär"
    folder = OUTPUT_DIR / output_folder
    folder.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    build_tables(connection, sql_file)
    for name, query in split_queries((SQL_DIR / sql_file).read_text(encoding="utf-8")):
        result = pd.read_sql_query(query, connection)
        result.to_csv(folder / f"{name}.csv", index=False)
        print(f"\n=== {name} ===\n{result.to_string(index=False)}")
    connection.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
