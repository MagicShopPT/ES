"""Migração do esquema original para stock por variante."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

SCHEMA_VERSION = 1


class MigrationError(RuntimeError):
    pass


def schema_version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def upgrade_variants(db):
    """Atualiza o esquema dentro da transação do chamador."""
    version = schema_version(db)
    if version == SCHEMA_VERSION:
        return False
    if version != 0:
        raise MigrationError(f"Versão de esquema desconhecida: {version}.")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise MigrationError("A base original contém referências inválidas.")

    db.execute("""
        CREATE TABLE variantes_produto (
            id INTEGER PRIMARY KEY,
            produto_id INTEGER NOT NULL REFERENCES produtos (id),
            tamanho TEXT NOT NULL DEFAULT '' COLLATE NOCASE
                CHECK (tamanho = trim(tamanho, char(9, 10, 11, 12, 13, 32))),
            cor TEXT NOT NULL DEFAULT '' COLLATE NOCASE
                CHECK (cor = trim(cor, char(9, 10, 11, 12, 13, 32))),
            stock INTEGER NOT NULL CHECK (stock >= 0),
            ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
            revisao INTEGER NOT NULL DEFAULT 0 CHECK (revisao >= 0),
            UNIQUE (produto_id, tamanho, cor),
            UNIQUE (id, produto_id)
        ) STRICT
    """)
    db.execute("""
        INSERT INTO variantes_produto (id, produto_id, stock)
        SELECT id, id, stock FROM produtos
    """)
    db.execute("ALTER TABLE linhas_encomenda RENAME TO linhas_encomenda_v0")
    db.execute("""
        CREATE TABLE linhas_encomenda (
            encomenda_id INTEGER NOT NULL REFERENCES encomendas (id),
            produto_id INTEGER NOT NULL REFERENCES produtos (id),
            variante_id INTEGER NOT NULL,
            nome_produto TEXT NOT NULL,
            tamanho TEXT NOT NULL,
            cor TEXT NOT NULL,
            quantidade INTEGER NOT NULL CHECK (quantidade > 0),
            preco_unitario_centimos INTEGER NOT NULL CHECK (preco_unitario_centimos >= 0),
            subtotal_centimos INTEGER GENERATED ALWAYS AS (quantidade * preco_unitario_centimos) STORED,
            PRIMARY KEY (encomenda_id, variante_id),
            FOREIGN KEY (variante_id, produto_id) REFERENCES variantes_produto (id, produto_id)
        ) STRICT
    """)
    db.execute("""
        INSERT INTO linhas_encomenda
            (encomenda_id, produto_id, variante_id, nome_produto, tamanho, cor, quantidade, preco_unitario_centimos)
        SELECT encomenda_id, produto_id, produto_id, nome_produto, '', '', quantidade, preco_unitario_centimos
        FROM linhas_encomenda_v0
    """)
    validate_copy(db)

    # A transação também reverte as alterações de esquema se a verificação final falhar.
    db.execute("DROP TABLE linhas_encomenda_v0")
    db.execute("ALTER TABLE produtos DROP COLUMN stock")
    if db.execute("PRAGMA foreign_key_check").fetchone():
        raise MigrationError("A base migrada contém referências inválidas.")
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    return True


def validate_copy(db):
    if db.execute("""
        SELECT 1 FROM produtos AS p LEFT JOIN variantes_produto AS v ON v.produto_id = p.id
        WHERE v.id IS NULL OR v.stock <> p.stock LIMIT 1
    """).fetchone():
        raise MigrationError("O stock da variante padrão difere do stock original.")

    same_count = db.execute("""
        SELECT (SELECT COUNT(*) FROM linhas_encomenda) = (SELECT COUNT(*) FROM linhas_encomenda_v0)
    """).fetchone()[0]
    changed_lines = db.execute("""
        SELECT encomenda_id, produto_id, nome_produto, quantidade, preco_unitario_centimos, subtotal_centimos
        FROM linhas_encomenda_v0
        EXCEPT
        SELECT encomenda_id, produto_id, nome_produto, quantidade, preco_unitario_centimos, subtotal_centimos
        FROM linhas_encomenda
    """).fetchone()
    if not same_count or changed_lines:
        raise MigrationError("As linhas históricas da base migrada diferem das originais.")

    mismatched_order = db.execute("""
        SELECT e.id FROM encomendas AS e LEFT JOIN linhas_encomenda AS l ON l.encomenda_id = e.id
        GROUP BY e.id HAVING e.total_centimos <> COALESCE(SUM(l.subtotal_centimos), 0)
        LIMIT 1
    """).fetchone()
    if mismatched_order:
        raise MigrationError(f"O total da encomenda {mismatched_order[0]} difere da soma das suas linhas.")


def migrate_file(path):
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=5)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("BEGIN IMMEDIATE")
        with db:
            return upgrade_variants(db)


def main():
    parser = argparse.ArgumentParser(description="Migra uma base SQLite existente para stock por variante.")
    parser.add_argument("--database", required=True, type=Path, help="Ficheiro SQLite a migrar.")
    args = parser.parse_args()
    try:
        changed = migrate_file(args.database)
    except (OSError, sqlite3.Error, MigrationError) as error:
        parser.exit(1, f"Falha na migração: {error}\n")
    print("Migração concluída." if changed else "O esquema já está atualizado.")


if __name__ == "__main__":
    main()
