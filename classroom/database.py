import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def open_database(path):
    connection = sqlite3.connect(path, timeout=8, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def initialize_database(path, *, screen=False):
    schema = (PROJECT_ROOT / 'schema.sql').read_text(encoding='utf-8')
    classroom_sql, screen_sql = schema.split('-- SCREEN DATABASE', 1)
    statements = screen_sql if screen else classroom_sql
    with closing(open_database(path)) as connection:
        connection.executescript('BEGIN IMMEDIATE;\n' + statements + '\nCOMMIT;')


@contextmanager
def write_transaction(connection):
    connection.execute('BEGIN IMMEDIATE')
    try:
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
