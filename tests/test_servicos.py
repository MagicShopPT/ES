import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest

from loja import accounts, create_app, repository, services
from loja.database import connection, init_db
from loja.demo import load_demo
from loja.validation import ValidationError, price_cents, whole_number


@pytest.mark.parametrize(("value", "expected"), [("0", 0), ("19,5", 1950), ("12.34", 1234), ("999999,99", 99999999)])
def test_preco_em_centimos(value, expected):
    assert price_cents(value) == expected


@pytest.mark.parametrize("value", ["-1", "NaN", "1,999", "1e4", "1000000", ""])
def test_preco_invalido(value):
    with pytest.raises(ValidationError, match="preço"):
        price_cents(value)


@pytest.mark.parametrize("quantity", ["0", "-1", "2,5", "1.0", "1e4", True])
def test_quantidade_invalida(quantity):
    with pytest.raises(ValidationError, match="inteiro"):
        whole_number(quantity, "quantidade", 1)


def edit_product(product, **changes):
    values = {
        "name": product["nome"], "description": product["descricao"], "category_id": product["categoria_id"],
        "price": "24,90", "stock": None, "active": True, "product_id": product["id"],
        "expected_revision": product["revisao"],
    }
    return services.save_product(**(values | changes))


def quote_for(cart):
    lines, _ = services.cart_summary(cart)
    return services.cart_quote(lines)


def place_order(buyer, cart, token=None):
    return services.confirm_order(buyer, cart, token or uuid4().hex, quote_for(cart))


def test_catalogo_e_validacao_de_categoria(app):
    with app.app_context():
        assert len(services.catalog()) == 12
        assert len(services.catalog_categories()) == 6
        assert len(services.catalog(category_id=1)) == 2
        assert load_demo() is False
        assert len(services.catalog()) == 12
        assert services.catalog_product(9999) is None
        with pytest.raises(ValidationError, match="não existe"):
            services.change_cart({}, 9999, 1)
        with pytest.raises(ValidationError, match="Stock insuficiente"):
            services.change_cart({}, 1, 19)

        edit_product(services.product(1), active=False)
        assert services.catalog_product(1) is None
        with pytest.raises(ValidationError, match="disponível"):
            services.change_cart({}, 1, 1)
        services.save_category("T-shirts", "", False, category_id=1)
        assert services.catalog_product(2) is None
        with pytest.raises(ValidationError, match="categoria ativa"):
            services.save_product("Nova peça", "", 1, "4", 0, True)
        with pytest.raises(ValidationError, match="categoria ativa"):
            services.save_product("Nova peça", "", 999, "4", 0, True)
        with pytest.raises(ValidationError, match="inteiro"):
            services.save_product("Stock negativo", "", 2, "4", "-1", True)


def test_total_preco_historico_e_confirmacao_repetida(app, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        cart = services.change_cart({}, 1, 2)
        cart = services.change_cart(cart, 11, 3)
        lines, total = services.cart_summary(cart)
        assert [line["subtotal"] for line in lines] == [4980, 2370]
        assert total == 7350
        token = uuid4().hex
        order_id = place_order(buyer, cart, token)
        assert services.confirm_order(buyer, {}, token, None) == order_id
        assert len(services.orders(buyer)) == 1
        assert services.product(1)["stock"] == 16

        edit_product(services.product(1), price="39,90", name="Nova designação")
        order, history = services.order_details(order_id, buyer_id=buyer)
        assert order["estado"] == "pendente"
        assert order["total_centimos"] == 7350
        assert history[0]["nome_produto"] == "T-shirt Lua de Ferro"
        assert history[0]["preco_unitario_centimos"] == 2490
        assert history[0]["subtotal_centimos"] == 4980


def test_variantes_normalizam_espacos_maiusculas_e_valores_opcionais(app):
    with app.app_context():
        standard, = services.product_variants(1)
        assert (standard["tamanho"], standard["cor"], standard["stock"]) == ("", "", 18)
        medium = services.save_variant(1, " M ", " A\u0301gua  Marinha ", 8, True)
        large = services.save_variant(1, "L", "Água Marinha", 4, True)
        black = services.save_variant(1, "M", "Preta", 3, True)
        assert [variant["id"] for variant in services.product_variants(1)] == [standard["id"], medium, large, black]
        assert repository.variant(medium)["cor"] == "Água Marinha"
        assert services.product(1)["stock"] == 33
        with pytest.raises(ValidationError, match="Já existe"):
            services.save_variant(1, "m", "água marinha", 9, True)
        with pytest.raises(ValidationError, match="Já existe"):
            services.save_variant(1, "  ", None, 9, True)
        with pytest.raises(ValidationError, match="inteiro"):
            services.save_variant(1, "XL", None, -1, True)


def test_compra_e_cancelamento_preservam_historico_e_stock_por_variante(app, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        medium = services.save_variant(1, "M", "Preta", 8, True)
        large = services.save_variant(1, "L", "Preta", 4, True)
        cart = services.add_product_to_cart({}, 1, str(medium), 2)
        cart = services.add_product_to_cart(cart, 1, str(large), 1)
        lines, total = services.cart_summary(cart)
        assert [line["variant"]["preco_centimos"] for line in lines] == [2490, 2490]
        assert total == 7470
        token = uuid4().hex
        order_id = place_order(buyer, cart, token)
        assert services.confirm_order(buyer, {}, token, None) == order_id
        assert repository.variant(medium)["stock"] == 6
        assert repository.variant(large)["stock"] == 3
        assert repository.variant(1)["stock"] == 18

        services.save_variant(1, "XL", "Branca", 6, False, medium, expected_revision=1)
        edit_product(services.product(1), price="39,90", name="Nova designação")
        order, history = services.order_details(order_id, buyer_id=buyer)
        assert order["total_centimos"] == 7470
        assert [(line["tamanho"], line["cor"], line["quantidade"], line["preco_unitario_centimos"])
                for line in history] == [("M", "Preta", 2, 2490), ("L", "Preta", 1, 2490)]
        assert {line["nome_produto"] for line in history} == {"T-shirt Lua de Ferro"}
        services.change_order_status(order_id, "cancelada")
        assert repository.variant(medium)["stock"] == 8
        assert repository.variant(large)["stock"] == 4
        with pytest.raises(ValidationError, match="mudança de estado"):
            services.change_order_status(order_id, "cancelada")
        assert repository.variant(medium)["stock"] == 8


def test_confirmacao_exige_rever_opcao_editada(app, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        variant_id = services.save_variant(1, "M", None, 8, True)
        cart = services.add_product_to_cart({}, 1, str(variant_id), 2)
        quote = quote_for(cart)
        services.save_variant(1, "L", "Preta", 8, True, variant_id, expected_revision=0)
        with pytest.raises(ValidationError, match="Reveja"):
            services.confirm_order(buyer, cart, uuid4().hex, quote)
        assert repository.variant(variant_id)["stock"] == 8
        assert services.orders(buyer) == []


@pytest.mark.parametrize("change", [{"price": "25,90"}, {"active": False}, {"stock": 0}])
def test_confirmacao_revalida_o_carrinho(app, password, change):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        cart = {"1": 2}
        quote = quote_for(cart)
        if "stock" in change:
            services.save_variant(1, None, None, change["stock"], True, variant_id=1, expected_revision=0)
        else:
            edit_product(services.product(1), **change)
        with pytest.raises(ValidationError):
            services.confirm_order(buyer, cart, uuid4().hex, quote)
        assert services.orders(buyer) == []
        assert services.product(1)["stock"] == change.get("stock", 18)


def test_falha_a_gravar_linha_anula_a_encomenda_e_stock(app, password, monkeypatch):
    insert_order_line = repository.insert_order_line

    def reject_second_line(order_id, variant, quantity):
        if variant["id"] == 2:
            raise sqlite3.IntegrityError("Falha de escrita simulada pelo teste.")
        return insert_order_line(order_id, variant, quantity)

    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        monkeypatch.setattr(repository, "insert_order_line", reject_second_line)
        with pytest.raises(sqlite3.IntegrityError):
            place_order(buyer, {"1": 1, "2": 1})
        assert services.orders(buyer) == []
        assert services.product(1)["stock"] == 18
        assert services.product(2)["stock"] == 14


def test_cancelamento_restaura_stock_uma_vez_e_estados_validos(app, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        first_order = place_order(buyer, {"1": 3})
        assert services.product(1)["stock"] == 15
        with pytest.raises(ValidationError):
            services.change_order_status(first_order, "enviada")
        services.change_order_status(first_order, "em_preparacao")
        services.change_order_status(first_order, "cancelada")
        assert services.product(1)["stock"] == 18
        assert services.order_details(first_order)[0]["estado"] == "cancelada"
        with pytest.raises(ValidationError):
            services.change_order_status(first_order, "cancelada")
        assert services.product(1)["stock"] == 18

        second_order = place_order(buyer, {"1": 1})
        services.change_order_status(second_order, "em_preparacao")
        services.change_order_status(second_order, "enviada")
        with pytest.raises(ValidationError):
            services.change_order_status(second_order, "cancelada")
        assert services.product(1)["stock"] == 17


def test_falha_ao_repor_stock_reverte_o_cancelamento(app, password, monkeypatch):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        medium = services.save_variant(1, "M", "Preta", 8, True)
        large = services.save_variant(1, "L", "Preta", 4, True)
        order_id = place_order(buyer, {str(medium): 2, str(large): 1})
        restore_stock = repository.restore_stock
        revision = repository.product(1)["revisao"]
        restored = []

        def fail_on_second_variant(variant_id, quantity):
            if variant_id == large:
                raise sqlite3.OperationalError("Falha de reposição simulada.")
            restore_stock(variant_id, quantity)
            restored.append(variant_id)

        with monkeypatch.context() as patch:
            patch.setattr(repository, "restore_stock", fail_on_second_variant)
            with pytest.raises(sqlite3.OperationalError, match="Falha de reposição"):
                services.change_order_status(order_id, "cancelada")

        assert restored == [medium]
        assert repository.order(order_id)["estado"] == "pendente"
        assert repository.variant(medium)["stock"] == 6
        assert repository.variant(large)["stock"] == 3
        assert repository.product(1)["revisao"] == revision

        services.change_order_status(order_id, "cancelada")
        assert repository.order(order_id)["estado"] == "cancelada"
        assert repository.variant(medium)["stock"] == 8
        assert repository.variant(large)["stock"] == 4


def test_confirmacao_recusa_variante_desativada_depois_da_revisao(app, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        variant_id = services.save_variant(1, "M", "Preta", 5, True)
        cart = {str(variant_id): 2}
        quote = quote_for(cart)
        services.save_variant(1, "M", "Preta", 5, False, variant_id=variant_id, expected_revision=0)

        with pytest.raises(ValidationError, match="disponível"):
            services.confirm_order(buyer, cart, uuid4().hex, quote)

        assert services.orders(buyer) == []
        assert repository.variant(variant_id)["stock"] == 5


def test_encomendas_concorrentes_nao_excedem_stock(app, password):
    with app.app_context():
        buyers = [accounts.register_buyer(f"comprador{i}@example.test", password) for i in (1, 2)]
        variant_id = services.save_variant(1, "M", "Preta", 18, True)
        cart = {str(variant_id): 12}
        quote = quote_for(cart)
    start = Barrier(2, timeout=5)

    def confirm(buyer):
        with app.app_context():
            start.wait()
            try:
                return services.confirm_order(buyer, cart, uuid4().hex, quote)
            except ValidationError as error:
                return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(confirm, buyers))

    assert sum(isinstance(result, int) for result in outcomes) == 1
    assert any(isinstance(result, str) and "Stock insuficiente" in result for result in outcomes)
    with app.app_context():
        assert repository.variant(variant_id)["stock"] == 6
        assert repository.variant(1)["stock"] == 18
        assert len(services.orders()) == 1


def test_confirmacao_concorrente_reutiliza_encomenda_com_o_mesmo_token(app, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        variant_id = services.save_variant(1, "M", "Preta", 5, True)
        cart = {str(variant_id): 2}
        quote = quote_for(cart)
        token = uuid4().hex

    start = Barrier(2, timeout=5)

    def confirm():
        with app.app_context():
            start.wait()
            return services.confirm_order(buyer, cart, token, quote)

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(confirm)
        second = pool.submit(confirm)
        order_id = first.result()
        assert second.result() == order_id

    with app.app_context():
        assert [order["id"] for order in services.orders(buyer)] == [order_id]
        line, = repository.order_lines(order_id)
        assert (line["variante_id"], line["quantidade"]) == (variant_id, 2)
        assert repository.variant(variant_id)["stock"] == 3


def test_edicao_antiga_nao_sobrescreve_stock(app, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)
        original = services.product(1)
        original_variant = repository.variant(1)
        place_order(buyer, {"1": 2})
        with pytest.raises(ValidationError, match="atualizado entretanto"):
            edit_product(original, name="Alteração desatualizada")
        with pytest.raises(ValidationError, match="atualizada entretanto"):
            services.save_variant(1, "", "", 25, True, variant_id=1, expected_revision=original_variant["revisao"])
        assert services.product(1)["stock"] == 16


def test_registo_perfis_e_persistencia(app, password):
    with app.app_context():
        with pytest.raises(ValidationError, match="e-mail"):
            accounts.register_buyer("sem-arroba", password)
        with pytest.raises(ValidationError, match="12"):
            accounts.register_buyer("comprador@example.test", "curta")
        buyer = accounts.register_buyer("Comprador@example.test", password)
        with pytest.raises(ValidationError, match="Já existe"):
            accounts.register_buyer("comprador@example.test", password)
        root = accounts.create_root("root@example.test", password)
        with pytest.raises(ValidationError, match="conta Root"):
            accounts.create_root("outro@example.test", password)
        admin = accounts.save_administrator(root, "admin@example.test", password)
        with pytest.raises(PermissionError):
            accounts.save_administrator(admin, "conta@example.test", password)
        with pytest.raises(ValidationError, match="não existe"):
            accounts.save_administrator(root, "root@example.test", "", user_id=root)
        with pytest.raises(PermissionError):
            place_order(admin, {"1": 1})
        order_id = place_order(buyer, {"1": 2})
        init_db()
        assert connection().execute("PRAGMA foreign_keys").fetchone()[0] == 1

    reopened = create_app({"SECRET_KEY": app.secret_key, "DATABASE": app.config["DATABASE"]})
    with reopened.app_context():
        user = accounts.authenticate("COMPRADOR@example.test", password)
        assert user["id"] == buyer
        assert user["perfil"] == accounts.BUYER
        assert user["password_hash"] != password
        assert services.order_details(order_id, buyer)[0]["total_centimos"] == 4980
        assert services.product(1)["stock"] == 16
