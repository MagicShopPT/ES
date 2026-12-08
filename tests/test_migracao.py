import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from loja import create_app, repository, services
from loja.database import connection, init_db
from loja.migrations import MigrationError, migrate_file
from loja.validation import ValidationError


@pytest.fixture
def legacy_database(tmp_path):
    schema = Path(__file__).resolve().parents[1] / "loja" / "schema.sql"
    path = tmp_path / "v0.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(schema.read_text(encoding="utf-8"))
        db.execute("INSERT INTO utilizadores (id, email, password_hash, perfil) VALUES (9, ?, ?, 'comprador')",
                   ("comprador@example.test", "hash-de-teste"))
        db.execute("INSERT INTO categorias (id, nome, descricao) VALUES (2, 'Roupa', '')")
        db.execute("""
            INSERT INTO produtos (id, nome, descricao, categoria_id, preco_centimos, stock, ativo, revisao)
            VALUES (17, 'Nome atual', '', 2, 2000, 5, 1, 4),
                   (23, 'Produto desativado', '', 2, 1300, 0, 0, 2)
        """)
        db.execute("""
            INSERT INTO encomendas (id, comprador_id, total_centimos, token_confirmacao, estado)
            VALUES (37, 9, 2500, 'token-historico', 'pendente'),
                   (38, 9, 1100, 'token-cancelado', 'cancelada')
        """)
        db.execute("""
            INSERT INTO linhas_encomenda (encomenda_id, produto_id, nome_produto, quantidade, preco_unitario_centimos)
            VALUES (37, 17, 'Nome histórico', 2, 1250),
                   (38, 23, 'Outro nome histórico', 1, 1100)
        """)
    return path


def test_migracao_preserva_dados_e_permite_cancelar_encomenda_antiga(legacy_database):
    app = create_app({"SECRET_KEY": "chave-de-teste", "DATABASE": legacy_database})
    with app.app_context(), pytest.raises(MigrationError, match="base já existe"):
        init_db()

    assert migrate_file(legacy_database) is True
    with app.app_context():
        db = connection()
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert "stock" not in {row["name"] for row in db.execute("PRAGMA table_info(produtos)")}
        assert repository.user(9)["password_hash"] == "hash-de-teste"
        assert repository.category(2)["nome"] == "Roupa"
        assert repository.product(17)["nome"] == "Nome atual"
        assert repository.product(17)["revisao"] == 4
        assert repository.product(23)["ativo"] == 0
        assert [tuple(row) for row in db.execute(
            "SELECT id, produto_id, tamanho, cor, stock FROM variantes_produto ORDER BY id"
        )] == [(17, 17, "", "", 5), (23, 23, "", "", 0)]

        order, lines = services.order_details(37, buyer_id=9)
        assert (order["total_centimos"], order["token_confirmacao"], order["estado"]) == (
            2500, "token-historico", "pendente",
        )
        line, = lines
        assert (line["variante_id"], line["nome_produto"], line["tamanho"], line["cor"],
                line["quantidade"], line["preco_unitario_centimos"], line["subtotal_centimos"]) == (
            17, "Nome histórico", "", "", 2, 1250, 2500,
        )
        canceled, canceled_lines = services.order_details(38, buyer_id=9)
        assert canceled["estado"] == "cancelada"
        assert canceled["total_centimos"] == 1100
        assert canceled_lines[0]["variante_id"] == 23
        with pytest.raises(ValidationError, match="mudança de estado"):
            services.change_order_status(38, "cancelada")
        assert repository.variant(23)["stock"] == 0
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.execute("DELETE FROM variantes_produto WHERE id = 17")
        services.save_variant(17, "M", "Preta", 5, True, variant_id=17, expected_revision=0)
        other = services.save_variant(17, "L", "Branca", 3, True)
        services.change_order_status(37, "cancelada")
        assert repository.variant(17)["stock"] == 7
        assert repository.variant(other)["stock"] == 3
        assert repository.product(17)["revisao"] == 7
    assert migrate_file(legacy_database) is False
    with app.app_context():
        assert repository.variant(17)["stock"] == 7
        assert services.order_details(37, buyer_id=9)[0]["estado"] == "cancelada"
        line, = services.order_details(37, buyer_id=9)[1]
        assert (line["tamanho"], line["cor"], line["preco_unitario_centimos"]) == ("", "", 1250)


def test_migracao_reverte_tabelas_e_dados_se_total_divergir(legacy_database):
    with closing(sqlite3.connect(legacy_database)) as db, db:
        db.execute("UPDATE encomendas SET total_centimos = 2600 WHERE id = 37")
    with pytest.raises(MigrationError, match="total da encomenda 37"):
        migrate_file(legacy_database)
    with closing(sqlite3.connect(legacy_database)) as db, db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 0
        assert db.execute("SELECT stock, revisao FROM produtos WHERE id = 17").fetchone() == (5, 4)
        assert db.execute("""
            SELECT nome_produto, preco_unitario_centimos FROM linhas_encomenda WHERE encomenda_id = 37
        """).fetchone() == ("Nome histórico", 1250)
        assert db.execute("""
            SELECT name FROM sqlite_schema WHERE name IN ('variantes_produto', 'linhas_encomenda_v0')
        """).fetchall() == []
        db.execute("UPDATE encomendas SET total_centimos = 2500 WHERE id = 37")
    assert migrate_file(legacy_database) is True


def test_migracao_recusa_base_com_referencias_invalidas(legacy_database):
    with closing(sqlite3.connect(legacy_database)) as db, db:
        db.execute("UPDATE linhas_encomenda SET produto_id = 99 WHERE encomenda_id = 37")
    with pytest.raises(MigrationError, match="referências inválidas"):
        migrate_file(legacy_database)
    with closing(sqlite3.connect(legacy_database)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 0
        assert db.execute("SELECT produto_id FROM linhas_encomenda WHERE encomenda_id = 37").fetchone()[0] == 99


def test_migracao_recusa_versao_desconhecida_sem_alteracoes(legacy_database):
    with closing(sqlite3.connect(legacy_database)) as db:
        db.execute("PRAGMA user_version = 9")
        db.commit()
    before = legacy_database.read_bytes()

    with pytest.raises(MigrationError, match="Versão de esquema desconhecida: 9"):
        migrate_file(legacy_database)

    assert legacy_database.read_bytes() == before


def test_sqlite_impede_variantes_invalidas_e_linhas_com_produto_incorreto(app):
    with app.app_context():
        db = connection()
        for size, color, stock in (("", "", 0), (None, "", 0), ("", None, 0), ("\t", "", 0), ("M", "", -1)):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(
                    "INSERT INTO variantes_produto (produto_id, tamanho, cor, stock) VALUES (1, ?, ?, ?)",
                    (size, color, stock),
                )
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.execute("INSERT INTO variantes_produto (produto_id, stock) VALUES (99, 1)")

        db.execute("INSERT INTO utilizadores (email, password_hash, perfil) VALUES (?, ?, 'comprador')",
                   ("comprador@example.test", "hash-de-teste"))
        order_id = repository.insert_order(1, 2000, "token")
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.execute("""
                INSERT INTO linhas_encomenda
                    (encomenda_id, produto_id, variante_id, nome_produto, tamanho, cor, quantidade, preco_unitario_centimos)
                VALUES (?, 1, 2, 'Nome', '', '', 1, 2000)
            """, (order_id,))
