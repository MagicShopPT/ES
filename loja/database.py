import sqlite3
from contextlib import contextmanager
from pathlib import Path
from unicodedata import combining, normalize

import click
from flask import current_app, g
from flask.cli import with_appcontext

from .migrations import SCHEMA_VERSION, MigrationError, schema_version, upgrade_variants


def unicode_casefold(value):
    return normalize("NFC", value.casefold())


def catalog_name_key(value):
    return "".join(char for char in normalize("NFD", value.casefold()) if not combining(char))


def connection():
    if "db" not in g:
        db = sqlite3.connect(current_app.config["DATABASE"], isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.create_function("unicode_casefold", 1, unicode_casefold, deterministic=True)
        db.create_function("catalog_name_key", 1, catalog_name_key, deterministic=True)
        g.db = db
    return g.db


def close_connection(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def transaction():
    db = connection()
    # Reserva a escrita antes de ler as linhas que a operação pode alterar.
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def init_db():
    Path(current_app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    db = connection()
    version = schema_version(db)
    if version == SCHEMA_VERSION:
        return
    if version or db.execute("SELECT 1 FROM sqlite_schema WHERE type = 'table'").fetchone():
        raise MigrationError("A base já existe. Use o comando de migração do esquema.")
    with current_app.open_resource("schema.sql") as schema, db:
        db.executescript(schema.read().decode("utf-8"))
        upgrade_variants(db)


@click.command("init-db")
@with_appcontext
def init_db_command():
    """Cria as tabelas da loja e preserva os dados existentes."""
    try:
        init_db()
    except MigrationError as error:
        raise click.ClickException(str(error)) from error
    click.echo("Base de dados inicializada.")


def init_app(app):
    app.teardown_appcontext(close_connection)
    app.cli.add_command(init_db_command)
